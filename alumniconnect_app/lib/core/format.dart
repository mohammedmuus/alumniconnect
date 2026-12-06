/// Short, plain time labels: "Just now", "5 min", "3 h", "Yesterday", "12 Mar".
String timeAgo(String? iso) {
  final when = DateTime.tryParse(iso ?? '')?.toLocal();
  if (when == null) return '';
  final diff = DateTime.now().difference(when);
  if (diff.inMinutes < 1) return 'Just now';
  if (diff.inMinutes < 60) return '${diff.inMinutes} min';
  if (diff.inHours < 24) return '${diff.inHours} h';
  if (diff.inDays == 1) return 'Yesterday';
  if (diff.inDays < 7) return '${diff.inDays} days';
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  final label = '${when.day} ${months[when.month - 1]}';
  return when.year == DateTime.now().year ? label : '$label ${when.year}';
}

String countLabel(int n, String one, String many) => n == 1 ? '1 $one' : '$n $many';
