from django.db import migrations

DEFAULTS = [
    ("Sports", "football, soccer, basketball, netball, volleyball, athletics, marathon, match, tournament, league, simba, yanga, gym, fitness, run, sports day"),
    ("Business", "business, startup, entrepreneur, company, market, sales, investment, finance, bank, trade, sme, biashara"),
    ("Technology", "technology, tech, software, app, coding, programming, computer, internet, ai, data, digital, it"),
    ("Health", "health, hospital, doctor, nurse, medical, clinic, wellness, blood donation, mental health, afya"),
    ("Education", "school, teacher, scholarship, university, college, exams, necta, study, students, tuition, education"),
    ("Faith", "eid, ramadan, mosque, church, prayer, quran, bible, dua, jummah, christmas, easter, iftar, qurbani"),
    ("Charity and giving", "charity, donate, donation, fundraising, orphanage, volunteer, giving, harambee, support, help"),
    ("Arts and culture", "music, art, film, culture, dance, poetry, theatre, photography, fashion, design"),
    ("Careers", "job, career, vacancy, internship, cv, interview, hiring, promotion, mentorship, ajira"),
    ("Reunions and events", "reunion, gala, dinner, meetup, get together, homecoming, anniversary, celebration"),
    ("Travel", "travel, trip, safari, zanzibar, tour, holiday, flight, visa, beach"),
    ("Science", "science, research, engineering, physics, chemistry, biology, mathematics, innovation"),
    ("Family", "wedding, baby, birth, family, marriage, harusi, condolences, funeral, msiba"),
    ("Current affairs", "news, government, election, policy, economy, budget, law, parliament"),
]


def add(apps, schema_editor):
    Interest = apps.get_model("tastes", "Interest")
    for order, (name, words) in enumerate(DEFAULTS):
        Interest.objects.get_or_create(name=name, defaults={"keywords": words, "order": order})


class Migration(migrations.Migration):
    dependencies = [("tastes", "0001_initial")]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
