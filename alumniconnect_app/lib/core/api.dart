import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:http/http.dart' as http;

import 'config.dart';
import 'store.dart';

/// One error shape for every failure, so screens only show [message] and
/// put [fields] under the matching inputs.
class ApiError implements Exception {
  ApiError(this.message, {this.status = 0, this.fields = const {}});

  final String message;
  final int status;
  final Map<String, String> fields;

  bool get offline => status == 0;

  String? field(String name) => fields[name];

  @override
  String toString() => message;
}

/// A file picked on the phone, sent as part of a form: either a path on
/// the phone or the file's bytes with its name.
class Upload {
  Upload(this.field, this.path)
      : bytes = null,
        filename = null;

  Upload.bytes(this.field, List<int> this.bytes, String this.filename) : path = '';

  final String field;
  final String path;
  final List<int>? bytes;
  final String? filename;
}

/// Talks to /api/v1/. Access tokens last ten minutes and stay in memory.
/// The refresh token changes every time it is used, and a refresh token
/// used twice ends the session on the server, so only one refresh ever
/// runs at a time.
class Api {
  Api(this.store, {http.Client? client}) : _http = client ?? http.Client();

  final Store store;
  final http.Client _http;

  String? _access;
  DateTime _accessUntil = DateTime.fromMillisecondsSinceEpoch(0);
  Future<bool>? _refreshing;

  /// Called when the server says the session is over.
  void Function()? onSessionEnded;

  /// Called when the server says this version is too old.
  void Function()? onUpdateRequired;

  bool get hasAccess => _access != null;

  Map<String, String> _headers({bool json = true}) => {
        'Accept': 'application/json',
        if (json) 'Content-Type': 'application/json; charset=utf-8',
        'X-App-Platform': AppConfig.platform,
        'X-App-Version': AppConfig.version,
      };

  Uri _uri(String path, [Map<String, String>? query]) {
    final clean = path.startsWith('/') ? path : '/$path';
    return Uri.parse('${AppConfig.api}$clean').replace(queryParameters: query?.isEmpty ?? true ? null : query);
  }

  // ─────────────────────────────────────────────────────────────
  // TOKENS
  // ─────────────────────────────────────────────────────────────

  /// Takes the token pair from a sign in or a refresh.
  Future<void> acceptTokens(Map<String, dynamic> data) async {
    final access = data['access'];
    final refresh = data['refresh'];
    if (access is! String || refresh is! String) {
      throw ApiError('Something went wrong. Please try again.');
    }
    // The new refresh token is saved before anything else, because the
    // old one stops working the moment the server issued this one.
    await store.saveRefresh(refresh);
    final seconds = data['expires_in'] is int ? data['expires_in'] as int : 600;
    _access = access;
    _accessUntil = DateTime.now().add(Duration(seconds: seconds - 30));
  }

  void clearTokens() {
    _access = null;
    _accessUntil = DateTime.fromMillisecondsSinceEpoch(0);
  }

  /// Gets a fresh access token. Returns false when the session is over.
  Future<bool> refresh() {
    return _refreshing ??= _doRefresh().whenComplete(() => _refreshing = null);
  }

  Future<bool> _doRefresh() async {
    final token = await store.refreshToken();
    if (token == null || token.isEmpty) return false;
    final http.Response response;
    try {
      response = await _http
          .post(_uri('/auth/refresh/'), headers: _headers(), body: jsonEncode({'refresh': token}))
          .timeout(AppConfig.timeout);
    } on SocketException {
      throw _offline();
    } on TimeoutException {
      throw _offline();
    } on http.ClientException {
      throw _offline();
    }
    if (response.statusCode == 426) {
      onUpdateRequired?.call();
      throw ApiError('Please update Alumni Connect to keep using it.', status: 426);
    }
    if (response.statusCode == 401) {
      clearTokens();
      return false;
    }
    final data = _decode(response);
    if (response.statusCode >= 400) throw _error(response.statusCode, data);
    await acceptTokens(data);
    return true;
  }

  Future<void> _ensureAccess() async {
    if (_access != null && DateTime.now().isBefore(_accessUntil)) return;
    final ok = await refresh();
    if (!ok) {
      onSessionEnded?.call();
      throw ApiError('Please sign in again.', status: 401);
    }
  }

  // ─────────────────────────────────────────────────────────────
  // REQUESTS
  // ─────────────────────────────────────────────────────────────
  Future<Map<String, dynamic>> get(String path, {Map<String, String>? query, bool auth = true}) {
    return _send(() => http.Request('GET', _uri(path, query)), auth: auth);
  }

  Future<Map<String, dynamic>> delete(String path) {
    return _send(() => http.Request('DELETE', _uri(path)), auth: true);
  }

  /// Headers for loading a protected file, such as a post photo, straight
  /// into an image widget.
  Future<Map<String, String>> fileHeaders() async {
    await _ensureAccess();
    return {'Authorization': 'Bearer $_access', 'X-App-Platform': AppConfig.platform, 'X-App-Version': AppConfig.version};
  }

  /// The bytes of a protected file, such as a voice note in a conversation.
  Future<Uint8List> download(String url) async {
    final headers = await fileHeaders();
    final http.Response response;
    try {
      response = await _http.get(Uri.parse(url), headers: headers).timeout(AppConfig.timeout * 3);
    } on SocketException {
      throw _offline();
    } on TimeoutException {
      throw _offline();
    } on http.ClientException {
      throw _offline();
    }
    if (response.statusCode != 200) throw ApiError('The file could not be opened.', status: response.statusCode);
    return response.bodyBytes;
  }

  Future<Map<String, dynamic>> post(String path, {Map<String, dynamic>? body, bool auth = true}) {
    return _send(() {
      final request = http.Request('POST', _uri(path));
      request.body = jsonEncode(body ?? const {});
      return request;
    }, auth: auth);
  }

  /// A form with files. Values are sent as text, true and false as "true" and "".
  Future<Map<String, dynamic>> multipart(String path, Map<String, dynamic> fields, List<Upload> files, {bool auth = true}) {
    return _send(() {
      final request = http.MultipartRequest('POST', _uri(path));
      fields.forEach((key, value) {
        if (value == null) return;
        if (value is bool) {
          if (value) request.fields[key] = 'true';
        } else {
          request.fields[key] = '$value';
        }
      });
      return request;
    }, auth: auth, files: files);
  }

  Future<Map<String, dynamic>> _send(http.BaseRequest Function() build, {required bool auth, List<Upload> files = const [], bool retried = false}) async {
    if (auth) await _ensureAccess();
    final request = build();
    final isJson = request is http.Request;
    request.headers.addAll(_headers(json: isJson));
    if (auth && _access != null) request.headers['Authorization'] = 'Bearer $_access';
    if (request is http.MultipartRequest) {
      for (final file in files) {
        final bytes = file.bytes;
        request.files.add(bytes != null
            ? http.MultipartFile.fromBytes(file.field, bytes, filename: file.filename)
            : await http.MultipartFile.fromPath(file.field, file.path));
      }
    }
    final http.Response response;
    try {
      final streamed = await _http.send(request).timeout(files.isEmpty ? AppConfig.timeout : AppConfig.timeout * 3);
      response = await http.Response.fromStream(streamed);
    } on SocketException {
      throw _offline();
    } on TimeoutException {
      throw _offline();
    } on http.ClientException {
      throw _offline();
    }
    if (response.statusCode == 426) {
      onUpdateRequired?.call();
      throw ApiError('Please update Alumni Connect to keep using it.', status: 426);
    }
    if (auth && response.statusCode == 401 && !retried) {
      // The access token ran out early, for example after the phone slept.
      clearTokens();
      return _send(build, auth: auth, files: files, retried: true);
    }
    final data = _decode(response);
    if (response.statusCode >= 400) {
      if (auth && response.statusCode == 401) onSessionEnded?.call();
      throw _error(response.statusCode, data);
    }
    return data;
  }

  Map<String, dynamic> _decode(http.Response response) {
    try {
      final data = jsonDecode(utf8.decode(response.bodyBytes));
      return data is Map<String, dynamic> ? data : <String, dynamic>{};
    } catch (_) {
      return <String, dynamic>{};
    }
  }

  ApiError _error(int status, Map<String, dynamic> data) {
    final fields = <String, String>{};
    final raw = data['fields'];
    if (raw is Map) {
      raw.forEach((key, value) {
        if (value is List && value.isNotEmpty) {
          fields['$key'] = '${value.first}';
        } else if (value is String) {
          fields['$key'] = value;
        }
      });
    }
    final message = data['error'] is String && (data['error'] as String).isNotEmpty
        ? data['error'] as String
        : status >= 500
            ? 'Something went wrong on our side. Please try again in a moment.'
            : 'Please check the details and try again.';
    return ApiError(message, status: status, fields: fields);
  }

  ApiError _offline() => ApiError('Check your internet connection and try again.');
}
