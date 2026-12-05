from django.db import migrations


def backfill_player_departments(apps, schema_editor):
    Player = apps.get_model('clubs', 'Player')
    CategoryPlayer = apps.get_model('clubs', 'CategoryPlayer')
    Team = apps.get_model('clubs', 'Team')
    TeamMember = apps.get_model('clubs', 'TeamMember')
    Match = apps.get_model('clubs', 'Match')

    pairs = set()

    for p_id, d_id in Player.objects.exclude(department_id__isnull=True).values_list('id', 'department_id'):
        pairs.add((p_id, d_id))

    for p_id, partner_id, d_id in CategoryPlayer.objects.exclude(
        category__tournament__department_id__isnull=True
    ).values_list('player_id', 'partner_id', 'category__tournament__department_id'):
        if p_id:
            pairs.add((p_id, d_id))
        if partner_id:
            pairs.add((partner_id, d_id))

    for cap_id, d_id in Team.objects.exclude(
        captain_id__isnull=True
    ).exclude(department_id__isnull=True).values_list('captain_id', 'department_id'):
        pairs.add((cap_id, d_id))

    for p_id, d_id in TeamMember.objects.exclude(
        team__department_id__isnull=True
    ).values_list('player_id', 'team__department_id'):
        if p_id:
            pairs.add((p_id, d_id))

    for pa, pa2, pb, pb2, md, td in Match.objects.values_list(
        'player_a_id', 'player_a2_id', 'player_b_id', 'player_b2_id', 'department_id', 'tournament__department_id'
    ):
        d_id = md or td
        if not d_id:
            continue
        for pid in (pa, pa2, pb, pb2):
            if pid:
                pairs.add((pid, d_id))

    through = Player.departments.through
    existing = set(through.objects.values_list('player_id', 'department_id'))
    to_create = [
        through(player_id=pid, department_id=did)
        for (pid, did) in pairs
        if (pid, did) not in existing
    ]
    if to_create:
        through.objects.bulk_create(to_create, ignore_conflicts=True)


class Migration(migrations.Migration):

    dependencies = [
        ('clubs', '0056_player_departments_alter_player_department'),
    ]

    operations = [
        migrations.RunPython(backfill_player_departments, migrations.RunPython.noop),
    ]
