from django.db import migrations


COLLECTIVE_KEYWORDS = (
    'futebol', 'futsal', 'society', 'basquete', 'basketball', 'handebol', 'handball',
    'vôlei', 'volei', 'voley', 'volleyball', 'rugby', 'hóquei', 'hoquei', 'polo aquático', 'polo aquatico',
)
INDIVIDUAL_OVERRIDES = (
    'futevôlei', 'futevolei', 'praia', 'beach', 'tênis', 'tenis', 'padel', 'squash', 'ping', 'mesa', 'badminton',
)


def fix_collective_departments(apps, schema_editor):
    Department = apps.get_model('clubs', 'Department')
    for dept in Department.objects.filter(sport_type='individual'):
        name_low = (dept.name or '').strip().lower()
        if any(k in name_low for k in INDIVIDUAL_OVERRIDES):
            continue
        if any(k in name_low for k in COLLECTIVE_KEYWORDS):
            dept.sport_type = 'collective'
            dept.save(update_fields=['sport_type'])


class Migration(migrations.Migration):

    dependencies = [
        ('clubs', '0058_match_friendly_set_format'),
    ]

    operations = [
        migrations.RunPython(fix_collective_departments, migrations.RunPython.noop),
    ]
