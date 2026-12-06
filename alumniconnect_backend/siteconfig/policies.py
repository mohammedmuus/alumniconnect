"""
The standard wording of the policy pages. Each page is saved in Site
settings, where staff can change it in the management portal. These
texts fill the fields once and are used again if a field is emptied.

Writing rules for the saved text: a line starting with "## " is a
heading, a blank line starts a new paragraph, and {site_name},
{organisation}, {email}, {phone}, {address} and {site_url} are filled in
from Site settings when the page is shown.
"""
import html
import re

from django.utils.safestring import mark_safe

DEFAULTS = {
    "privacy_text": (
        "{organisation} runs {site_name}, the website and the Android and iPhone apps where former students find each other, share news, go to events, find work and mentors, and give to their schools. This page explains what we collect, why, who else handles it and the choices you have. It follows the Personal Data Protection Act of Tanzania.\n"
        "\n"
        "## What we collect\n"
        "\n"
        "What you give us when you join. Your name, email address, phone number, password, the schools and years you finished Form 4 and Form 6, and the member ID we give you.\n"
        "\n"
        "What you add to your profile. A photo and cover picture, headline, workplace, field of work, city, country and a short about. You choose whether other members see your email, phone and workplace, and whether you show in the member directory.\n"
        "\n"
        "What you share. Posts, comments, likes, photos, videos and documents you attach, messages, voice notes and files you send in a conversation, reactions, connection invitations, mentoring requests, job posts and applications with the CV you upload, answers to tests you are invited to take, event registrations and tickets, and reports you send about posts or members.\n"
        "\n"
        "Giving and payments. When you give or pay an event fee we keep the amount, the campaign or event, your name and contact details and the payment reference. Mobile money payments are handled by AzamPay. We never see or keep your mobile money PIN.\n"
        "\n"
        "Your device and sign in. The type of phone, app version, a random number for each app install, your IP address and the times you sign in. We use these to keep your account safe, to tell you about a new sign in and to end sessions you do not recognise.\n"
        "\n"
        "Camera, photos and microphone. The app asks before it uses them, and only when you choose to take a photo, pick a file or record a voice note. Nothing is recorded in the background.\n"
        "\n"
        "Notifications. The app checks for new messages and invitations every so often so it can show them in your notification bar and on the app icon. You can turn notifications off in your phone settings at any time.\n"
        "\n"
        "## How we use it\n"
        "\n"
        "To run your account and show your profile to other members as you chose. To deliver your posts, messages and invitations. To suggest classmates you may know. To handle event registrations, tickets, job applications, mentoring and giving. To send you emails about your account and, if you allow it, about invitations, messages and events. To keep the service safe, stop spam and misuse, and look into reports. To meet our legal duties, for example keeping records of gifts.\n"
        "\n"
        "We do not sell your data. We do not show advertising, and we do not use tracking or advertising tools in the website or the apps.\n"
        "\n"
        "## Who else handles your data\n"
        "\n"
        "Only the services we need to run {site_name}, each limited to its own task: our hosting provider, which stores the website, database and files; our email provider, which sends account emails; AzamPay, which handles mobile money payments; and Talsec, whose security check in the apps looks for signs that a phone was tampered with so we can protect your account. We may also share data when the law requires it.\n"
        "\n"
        "Other members see what you post and what your privacy settings allow. A job poster sees your application and CV. An event organiser sees your registration.\n"
        "\n"
        "## How long we keep it\n"
        "\n"
        "We keep your data while your account is open. When you close it, your sign in, profile, posts, comments, messages and files are deleted. Gift and event payment records stay for our accounts, with your name and contact details removed. Copies in our backups are replaced as new backups are made. Security logs are kept for up to one year.\n"
        "\n"
        "## Your choices\n"
        "\n"
        "You can see and change your profile and privacy settings at any time, download your member card, block or report any member, and close your account from Settings on the website or More in the app. You can also ask us for a copy of your data, or to correct or delete it, by writing to {email}. See how to delete your account ({site_url}/delete-account/).\n"
        "\n"
        "## Keeping it safe\n"
        "\n"
        "Connections to {site_name} are encrypted. Passwords are stored in a form that cannot be read back. Files members share are not public and open only for people allowed to see them. Staff need a separate sign in and every staff action is recorded.\n"
        "\n"
        "## Children\n"
        "\n"
        "{site_name} is for people who have left school. We do not knowingly accept members under 16. If you think a child has joined, write to us and we will close the account.\n"
        "\n"
        "## Changes and contact\n"
        "\n"
        "If we change this policy we will update this page and tell members in the app when the change matters. Questions go to {email} or {phone}. Our address is {address}."
    ),
    "terms_text": (
        "These terms are the agreement between you and {organisation} for using {site_name} on the website and in the apps. By joining you accept them, together with the privacy policy ({site_url}/privacy/) and the community rules ({site_url}/community-rules/).\n"
        "\n"
        "## Joining\n"
        "\n"
        "You must be a former student of one of the schools on {site_name} and at least 16 years old. Give your real name and correct school details, keep your password private and tell us if you think someone else used your account. One person, one account.\n"
        "\n"
        "## What you share\n"
        "\n"
        "You own what you post. You give us permission to store it and show it to the members you chose, only to run {site_name}. You are responsible for what you share and must have the right to share it.\n"
        "\n"
        "## No tolerance for abuse\n"
        "\n"
        "There is no place on {site_name} for harassment, threats, hate, sexual content, scams, spam or anything that puts a child at risk. Content like this is removed and the account behind it can be suspended or closed without notice. Everything that is not allowed is listed in the community rules ({site_url}/community-rules/). You can report any post or member and block anyone. The team reviews reports within 24 hours.\n"
        "\n"
        "## Jobs, mentoring and events\n"
        "\n"
        "Members and partners post jobs, offer mentoring and run events. {organisation} looks at what is shared and removes what breaks the rules, but is not the employer, mentor or organiser, and does not promise any job or result. Never pay anyone to get a job you found here, and report it to us if you are asked to.\n"
        "\n"
        "## Giving and payments\n"
        "\n"
        "Gifts go to the campaign you chose. Mobile money payments are handled by AzamPay. A gift that went through cannot be taken back from the app; write to us if something went wrong and we will look at it. Event fees follow what the event page says.\n"
        "\n"
        "## Closing an account\n"
        "\n"
        "You can close your account at any time from Settings or More. We may suspend or close an account that breaks these terms, and we will tell you why unless the law or someone's safety stops us.\n"
        "\n"
        "## The service\n"
        "\n"
        "We work to keep {site_name} running and safe but cannot promise it will never be interrupted. We are not liable for loss caused by other members, by events or jobs we do not run, or by things outside our control, as far as the law allows.\n"
        "\n"
        "## Changes and law\n"
        "\n"
        "We may update these terms and will tell members in the app when a change matters. The laws of the United Republic of Tanzania apply. Questions go to {email}."
    ),
    "community_text": (
        "{site_name} is a place for former classmates to help each other. These rules apply to posts, comments, messages, profiles, job posts and events, on the website and in the apps.\n"
        "\n"
        "## Be respectful\n"
        "\n"
        "Disagree with ideas, not people. No insults, bullying, stalking or threats. Do not keep messaging someone who has not replied or who asked you to stop.\n"
        "\n"
        "## Not allowed\n"
        "\n"
        "Hate or attacks on people for their tribe, religion, race, sex, disability or where they come from. Sexual content, nudity or sexual messages. Anything that sexualises or endangers a child. Violence, threats or praise for violence. Scams, fake jobs, asking for money to get a job, pyramid schemes and spam. Pretending to be someone else or a fake profile. Sharing someone's private details, photos or messages without their permission. Content that breaks the law or someone's copyright.\n"
        "\n"
        "## Keep it real\n"
        "\n"
        "Use your real name and correct school details. Post jobs and events that are real, with honest details. Say clearly when a post is an advert.\n"
        "\n"
        "## Report and block\n"
        "\n"
        "Report a post from its menu, or a member from their profile. Block anyone from their profile: you will no longer see each other or be able to message each other. The team reviews reports within 24 hours, removes content that breaks these rules and can suspend or close accounts. Reports are private. The member is not told who reported them.\n"
        "\n"
        "If someone is in danger, contact the police first."
    ),
    "child_safety_text": (
        "{organisation} does not allow child sexual abuse or exploitation of any kind on {site_name}. These are our standards.\n"
        "\n"
        "## What is not allowed\n"
        "\n"
        "Any image, video, text or link that sexualises a child. Contacting a child to groom or exploit them. Asking a child for images, to meet, or to keep a conversation secret. Sharing or asking for such material in posts, comments, messages or files.\n"
        "\n"
        "## Who can join\n"
        "\n"
        "{site_name} is for former students aged 16 and over. Accounts found to belong to younger children are closed.\n"
        "\n"
        "## What we do\n"
        "\n"
        "Members can report any post or member from inside the website and the apps, and block anyone. The team watches what is shared and hides anything that breaks these standards. Reports about child safety are reviewed first. When we find this material we remove it, close the account, keep the records the law asks for and report it to the Tanzania Police Force and other authorities as the law requires.\n"
        "\n"
        "## Contact\n"
        "\n"
        "To report a concern about a child, or for questions about these standards, write to {email} or call {phone}. The person who receives these reports is the {organisation} team lead for member safety."
    ),
    "deletion_text": (
        "You can delete your {site_name} account yourself at any time. It takes a minute.\n"
        "\n"
        "## In the app\n"
        "\n"
        "Open the app, tap More, then Close my account. Type your password to confirm.\n"
        "\n"
        "## On the website\n"
        "\n"
        "Sign in, open your profile, choose Settings and press Close account at the bottom of the page.\n"
        "\n"
        "## If you cannot sign in\n"
        "\n"
        "Write to {email} from the email address on your account and ask us to delete it. We will confirm and delete it within 7 days.\n"
        "\n"
        "## What is deleted\n"
        "\n"
        "Your sign in, profile, photo, posts, comments, likes, messages, files, connections, mentoring requests and job applications are deleted, and you are signed out on every phone.\n"
        "\n"
        "## What is kept\n"
        "\n"
        "Records of gifts and event payments stay for our accounts, with your name, email and phone removed. Copies in backups are replaced as new backups are made, within 30 days."
    ),
}


def fill(text, site, site_url):
    values = {"site_name": site.site_name, "organisation": site.organisation_name, "email": site.email, "phone": site.phone or site.email,
              "address": site.address, "site_url": site_url.rstrip("/")}
    return re.sub(r"\{(site_name|organisation|email|phone|address|site_url)\}", lambda m: str(values[m.group(1)] or ""), text)


def render(text):
    """Headings and paragraphs from saved text. Everything is escaped first; links and emails become links."""
    from feed.mentions import links

    out = []
    for block in re.split(r"\n\s*\n", text.strip()):
        block = block.strip()
        if not block:
            continue
        if block.startswith("## "):
            out.append(f"<h2>{html.escape(block[3:].strip())}</h2>")
        else:
            out.append(f"<p>{links(block)}</p>")
    return mark_safe("".join(out))
