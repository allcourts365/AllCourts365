import datetime
from django.utils import timezone
from .models import Category, Match, Court, Tournament

def generate_knockout_schedule(tournament_id, reset_pending=False):
    try:
        tournament = Tournament.objects.get(id=tournament_id)
        club = tournament.club

        if not tournament.start_date or not tournament.end_date:
            return False, "Torneio sem data de início ou fim definidas."
        
        courts = list(Court.for_context(club, department=tournament.department, is_knockout_court=True))
        if not courts:
            if tournament.department:
                return False, f"Não há quadras/campos marcados para torneios eliminatórios no esporte '{tournament.department.name}'."
            return False, "O clube não possui quadras/campos marcados para torneios eliminatórios."

        if reset_pending:
            Match.objects.filter(
                tournament=tournament,
                is_bye=False,
                status='pending'
            ).update(
                scheduled_datetime=None,
                court=None,
                schedule_status='unagendado'
            )

        unscheduled_matches = list(Match.objects.filter(
            tournament=tournament, 
            is_bye=False,
            status='pending',
            scheduled_datetime__isnull=True
        ).select_related('team_a', 'team_b').prefetch_related(
            'previous_matches',
            'team_a__team_memberships',
            'team_b__team_memberships',
        ).order_by('round_number', 'position_in_bracket', 'id'))

        if not unscheduled_matches:
            return True, "Nenhum jogo pendente de agendamento."

        match_duration = tournament.match_duration or 90
        duration_delta = datetime.timedelta(minutes=match_duration)

        current_date = tournament.start_date
        end_date = tournament.end_date

        participant_daily_matches = {}
        participant_free_time = {}  # Tracks when the player/team is next available globally
        match_end_times = {}  # Tracks end datetime of scheduled matches by match.id

        # Pré-carrega horários de jogos já agendados anteriormente (para respeitar dependências de fase)
        for existing_m in Match.objects.filter(tournament=tournament, scheduled_datetime__isnull=False):
            match_end_times[existing_m.id] = existing_m.scheduled_datetime + duration_delta

        def get_daily_availability(date_obj):
            weekday = date_obj.weekday()
            open_time = club.weekday_open if weekday < 5 else (club.saturday_open if weekday == 5 else club.sunday_open)
            close_time = club.weekday_close if weekday < 5 else (club.saturday_close if weekday == 5 else club.sunday_close)
            if not open_time or not close_time: return None, None
            
            start_dt = timezone.make_aware(datetime.datetime.combine(date_obj, open_time))
            close_dt = timezone.make_aware(datetime.datetime.combine(date_obj, close_time))
            return {c.id: start_dt for c in courts}, close_dt

        court_availability, day_close_dt = get_daily_availability(current_date)
        matches_scheduled = 0

        for match in unscheduled_matches:
            scheduled = False
            # Rastreia TODOS os participantes (equipes/duplas + cada atleta do elenco + simples)
            # para evitar conflito simultâneo e respeitar limite diário mesmo jogando Simples + Duplas!
            p_keys = []
            if match.team_a_id or match.team_b_id:
                for tm in (match.team_a, match.team_b):
                    if not tm:
                        continue
                    tk = f"t_{tm.id}"
                    if tk not in p_keys:
                        p_keys.append(tk)
                    if tm.captain_id:
                        pk = f"p_{tm.captain_id}"
                        if pk not in p_keys:
                            p_keys.append(pk)
                    for mem in tm.team_memberships.all():
                        pk = f"p_{mem.player_id}"
                        if pk not in p_keys:
                            p_keys.append(pk)
            else:
                for pid in (match.player_a_id, match.player_a2_id, match.player_b_id, match.player_b2_id):
                    if pid:
                        k = f"p_{pid}"
                        if k not in p_keys:
                            p_keys.append(k)

            # Partidas de fases seguintes só podem começar após o término das partidas anteriores que as alimentam
            min_start_from_prev = None
            for prev_m in match.previous_matches.all():
                prev_end = match_end_times.get(prev_m.id)
                if prev_end and (min_start_from_prev is None or prev_end > min_start_from_prev):
                    min_start_from_prev = prev_end

            while not scheduled and current_date <= end_date:
                if not court_availability:
                    current_date += datetime.timedelta(days=1)
                    court_availability, day_close_dt = get_daily_availability(current_date)
                    continue

                if current_date not in participant_daily_matches:
                    participant_daily_matches[current_date] = {}

                # Regra: limite de 2 jogos por dia por atleta/equipe (somando Simples + Duplas!)
                if any(participant_daily_matches[current_date].get(pk, 0) >= 2 for pk in p_keys):
                    current_date += datetime.timedelta(days=1)
                    court_availability, day_close_dt = get_daily_availability(current_date)
                    continue

                sorted_courts = sorted(court_availability.items(), key=lambda x: x[1])
                
                court_assigned = False
                for court_id, next_avail in sorted_courts:
                    # Garantir que nenhum jogador/equipe jogue em dois lugares ao mesmo tempo
                    candidates = [next_avail]
                    for pk in p_keys:
                        if pk in participant_free_time:
                            candidates.append(participant_free_time[pk])
                    if min_start_from_prev:
                        candidates.append(min_start_from_prev)
                    proposed_start = max(candidates)
                    proposed_end = proposed_start + duration_delta

                    # Regra: O final do jogo não pode exceder o fechamento do clube
                    if proposed_end > day_close_dt:
                        continue 

                    match.scheduled_datetime = proposed_start
                    match.court_id = court_id
                    match.schedule_status = 'agendado'
                    match.save()

                    court_availability[court_id] = proposed_end
                    match_end_times[match.id] = proposed_end
                    for pk in p_keys:
                        participant_free_time[pk] = proposed_end
                        participant_daily_matches[current_date][pk] = participant_daily_matches[current_date].get(pk, 0) + 1
                    
                    scheduled = True
                    matches_scheduled += 1
                    court_assigned = True
                    break 

                if not court_assigned:
                    current_date += datetime.timedelta(days=1)
                    court_availability, day_close_dt = get_daily_availability(current_date)

            if not scheduled:
                return False, f"Não foi possível agendar todos os jogos. {matches_scheduled} jogos agendados."

        return True, f"{matches_scheduled} jogos agendados com sucesso."
    except Exception as e:
        return False, str(e)
