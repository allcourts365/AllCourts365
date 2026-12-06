from datetime import datetime, timedelta
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q, Sum
from django.utils import timezone

from .models import (
    Club, Department, Court, Player, Team, TeamMember,
    Match, MatchGoalScorer, Tournament, CategoryPlayer
)
from core.models import Message


def _user_player_profiles(user):
    return Player.objects.filter(user=user).select_related('club', 'department')


def _is_captain_of(user, team):
    if not user.is_authenticated or not team:
        return False
    if user.is_superuser:
        return True
    return team.captain and team.captain.user_id == user.id


def _is_match_captain(user, match):
    """
    Retorna (is_authorized_participant, my_team, opp_team, my_player).
    - Em partidas coletivas/duplas (team_a/team_b): apenas os capitães das equipes.
    - Em amistosos individuais (player_a/player_b sem equipe): os próprios atletas.
    """
    if not user.is_authenticated:
        return False, None, None, None
    if match.team_a_id or match.team_b_id:
        if match.team_a and match.team_a.captain and match.team_a.captain.user_id == user.id:
            return True, match.team_a, match.team_b, match.team_a.captain
        if match.team_b and match.team_b.captain and match.team_b.captain.user_id == user.id:
            return True, match.team_b, match.team_a, match.team_b.captain
        return False, None, None, None
    if match.is_friendly:
        if match.player_a and match.player_a.user_id == user.id:
            return True, None, None, match.player_a
        if match.player_b and match.player_b.user_id == user.id:
            return True, None, None, match.player_b
    return False, None, None, None


def _opponent_user_for_match(match, my_player, opp_team):
    if opp_team and opp_team.captain:
        return opp_team.captain.user
    if match.player_a_id and match.player_b_id and my_player:
        return match.player_b.user if my_player.id == match.player_a_id else match.player_a.user
    return None


def _actor_label_for_match(my_team, my_player):
    if my_team:
        return my_team.name
    if my_player:
        return my_player.name
    return 'Seu adversário'


def _check_schedule_conflict(court, dt, duration_minutes=90, exclude_match_id=None):
    """
    Verifica se a quadra/campo já possui partida agendada (torneio ou amistoso)
    ou proposta pendente colidindo com [dt, dt + duration_minutes).
    Retorna (has_conflict: bool, message: str).
    """
    if not court or not dt:
        return False, ''

    new_start = dt
    new_end = dt + timedelta(minutes=duration_minutes)
    window_start = new_start - timedelta(hours=4)
    window_end = new_end + timedelta(hours=4)

    # 1. Partidas já agendadas oficialmente (torneios + amistosos)
    scheduled_qs = Match.objects.filter(
        court=court,
        scheduled_datetime__range=(window_start, window_end),
    ).exclude(status='cancelled').exclude(friendly_status='declined')
    if exclude_match_id:
        scheduled_qs = scheduled_qs.exclude(id=exclude_match_id)

    for other in scheduled_qs.select_related('tournament', 'player_a', 'player_b', 'team_a', 'team_b'):
        other_dur = (other.tournament.match_duration if (other.tournament_id and other.tournament.match_duration) else 90)
        other_start = other.scheduled_datetime
        other_end = other_start + timedelta(minutes=other_dur)
        if new_start < other_end and new_end > other_start:
            local_s = timezone.localtime(other_start).strftime('%d/%m/%Y às %H:%M')
            local_e = timezone.localtime(other_end).strftime('%H:%M')
            origem = other.tournament.name if other.tournament_id else 'Amistoso'
            return True, (
                f'Conflito de horário: a quadra "{court.name}" já está reservada em {local_s}–{local_e} '
                f'({other.participant_a_name} vs {other.participant_b_name} — {origem}). Escolha outro horário ou quadra.'
            )

    # 2. Propostas pendentes aguardando confirmação na mesma quadra
    proposed_qs = Match.objects.filter(
        proposed_court=court,
        schedule_status='aguardando_adversario',
        proposed_datetime__range=(window_start, window_end),
    ).exclude(status='cancelled').exclude(friendly_status='declined')
    if exclude_match_id:
        proposed_qs = proposed_qs.exclude(id=exclude_match_id)

    for other in proposed_qs.select_related('tournament', 'player_a', 'player_b', 'team_a', 'team_b'):
        other_dur = (other.tournament.match_duration if (other.tournament_id and other.tournament.match_duration) else 90)
        other_start = other.proposed_datetime
        other_end = other_start + timedelta(minutes=other_dur)
        if new_start < other_end and new_end > other_start:
            local_s = timezone.localtime(other_start).strftime('%d/%m/%Y às %H:%M')
            local_e = timezone.localtime(other_end).strftime('%H:%M')
            return True, (
                f'Conflito de horário: já existe uma reserva pendente na quadra "{court.name}" em {local_s}–{local_e}. '
                f'Escolha outro horário ou quadra.'
            )

    return False, ''


def _is_club_admin(user, club):
    if not user.is_authenticated or not club:
        return False
    if user.is_superuser:
        return True
    return club.administrators.filter(id=user.id).exists() or club.departments.filter(administrators=user).exists()


def _notify_user(sender, recipient_user, subject, body, match=None):
    if recipient_user and sender and recipient_user.id != sender.id:
        Message.objects.create(
            sender=sender,
            recipient=recipient_user,
            subject=subject,
            body=body,
            related_match=match,
        )


@login_required
def my_teams(request):
    user = request.user
    my_profiles = list(_user_player_profiles(user))
    my_profile_ids = [p.id for p in my_profiles]
    my_clubs = list(Club.objects.filter(id__in=[p.club_id for p in my_profiles]).prefetch_related('departments'))

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'create_team':
            club_id = request.POST.get('club_id')
            dept_id = request.POST.get('department_id') or None
            team_type = request.POST.get('team_type') or 'equipe'
            if team_type not in ('equipe', 'dupla'):
                team_type = 'equipe'
            name = (request.POST.get('name') or '').strip()
            logo = request.FILES.get('logo')

            if not name or not club_id:
                messages.error(request, 'Informe o clube e o nome da equipe/dupla.')
                return redirect('clubs:my_teams')

            captain_profile = next((p for p in my_profiles if str(p.club_id) == str(club_id)), None)
            if not captain_profile:
                messages.error(request, 'Você precisa ter um perfil de atleta vinculado a este clube para criar uma equipe/dupla.')
                return redirect('clubs:my_teams')

            club = captain_profile.club
            department = None
            if dept_id:
                department = Department.objects.filter(id=dept_id, club=club, is_active=True).first()

            if Team.objects.filter(club=club, name__iexact=name).exists():
                messages.error(request, f'Já existe uma equipe/dupla chamada "{name}" neste clube.')
                return redirect('clubs:my_teams')

            team = Team.objects.create(
                club=club,
                department=department,
                team_type=team_type,
                name=name,
                logo=logo,
                captain=captain_profile,
            )
            label = 'Dupla' if team_type == 'dupla' else 'Equipe'
            messages.success(request, f'{label} "{team.name}" criada com sucesso! Você é o capitão.')
            return redirect('clubs:my_teams')

        elif action == 'add_member':
            team = get_object_or_404(Team, id=request.POST.get('team_id'))
            if not (_is_captain_of(user, team) or _is_club_admin(user, team.club)):
                messages.error(request, 'Apenas o capitão da equipe pode adicionar atletas.')
                return redirect('clubs:my_teams')

            player_id = request.POST.get('player_id')
            jersey_raw = (request.POST.get('jersey_number') or '').strip()
            role = request.POST.get('role') or 'player'
            if role not in ('player', 'staff'):
                role = 'player'

            player = Player.objects.filter(id=player_id, club=team.club).first()
            if not player:
                messages.error(request, 'Atleta não encontrado neste clube.')
                return redirect('clubs:my_teams')

            jersey_number = int(jersey_raw) if jersey_raw.isdigit() else None
            member, created = TeamMember.objects.update_or_create(
                team=team,
                player=player,
                defaults={'role': role, 'jersey_number': jersey_number}
            )
            if created:
                messages.success(request, f'{player.name} foi adicionado ao elenco de {team.name}.')
                _notify_user(
                    user, player.user,
                    f"Você entrou na equipe {team.name}",
                    f"{team.captain.name if team.captain else 'A administração'} adicionou você ao elenco da equipe {team.name} ({team.club.name})."
                )
            else:
                messages.info(request, f'Dados de {player.name} na equipe {team.name} atualizados.')
            return redirect('clubs:my_teams')

        elif action == 'remove_member':
            team = get_object_or_404(Team, id=request.POST.get('team_id'))
            if not (_is_captain_of(user, team) or _is_club_admin(user, team.club)):
                messages.error(request, 'Apenas o capitão da equipe pode remover atletas.')
                return redirect('clubs:my_teams')

            member_id = request.POST.get('member_id')
            membership = TeamMember.objects.filter(id=member_id, team=team).select_related('player').first()
            if membership:
                if membership.player_id == team.captain_id:
                    messages.error(request, 'Transfira a capitania antes de remover o capitão atual.')
                else:
                    pname = membership.player.name
                    membership.delete()
                    messages.success(request, f'{pname} removido(a) da equipe {team.name}.')
            return redirect('clubs:my_teams')

        elif action == 'transfer_captain':
            team = get_object_or_404(Team, id=request.POST.get('team_id'))
            if not (_is_captain_of(user, team) or _is_club_admin(user, team.club)):
                messages.error(request, 'Apenas o capitão atual pode transferir a capitania.')
                return redirect('clubs:my_teams')

            new_cap_id = request.POST.get('new_captain_id')
            new_cap = Player.objects.filter(id=new_cap_id, club=team.club, team_memberships__team=team).first()
            if new_cap:
                old_cap_id = team.captain_id
                team.captain = new_cap
                team.save()
                if old_cap_id and old_cap_id != new_cap.id:
                    TeamMember.objects.filter(team=team, player_id=old_cap_id).update(role='player')
                messages.success(request, f'Capitania de {team.name} transferida para {new_cap.name}.')
            return redirect('clubs:my_teams')

    teams = list(
        Team.objects.filter(
            Q(captain_id__in=my_profile_ids) | Q(team_memberships__player_id__in=my_profile_ids),
            is_active=True
        ).select_related('club', 'department', 'captain').prefetch_related('team_memberships__player').distinct()
    )

    club_players_map = {}
    for c in my_clubs:
        club_players_map[c.id] = list(
            Player.objects.filter(club=c).exclude(name__iexact='BYE').order_by('name')
        )

    from urllib.parse import quote
    for t in teams:
        t.user_is_captain = _is_captain_of(user, t) or _is_club_admin(user, t.club)
        existing_ids = {m.player_id for m in t.team_memberships.all()}
        t.available_players = [p for p in club_players_map.get(t.club_id, []) if p.id not in existing_ids]
        t.invite_url = request.build_absolute_uri(reverse('clubs:join_team_by_code', args=[t.invite_code]))
        wa_msg = f"Venha jogar na equipe {t.name} no AllCourts365! Entre pelo link:\n{t.invite_url}"
        t.whatsapp_invite_url = f"https://wa.me/?text={quote(wa_msg)}"

    return render(request, 'my_teams.html', {
        'teams': teams,
        'my_clubs': my_clubs,
        'my_profiles': my_profiles,
    })


@login_required
def join_team_by_code(request, invite_code):
    team = get_object_or_404(Team, invite_code__iexact=invite_code.strip(), is_active=True)
    user = request.user
    player_profile = Player.objects.filter(user=user, club=team.club).first()
    if not player_profile:
        default_name = (user.get_full_name() or user.username).strip()
        player_profile, _ = Player.objects.get_or_create(
            club=team.club,
            name=default_name,
            defaults={'user': user, 'department': team.department}
        )
        if not player_profile.user:
            player_profile.user = user
            player_profile.save(update_fields=['user'])

    _, created = TeamMember.objects.get_or_create(
        team=team,
        player=player_profile,
        defaults={'role': 'player'}
    )
    if created:
        messages.success(request, f'Você entrou para a equipe {team.name} ({team.club.name})!')
        _notify_user(
            user, team.captain.user if team.captain else None,
            f"Novo atleta na equipe {team.name}",
            f"{player_profile.name} entrou no elenco da equipe {team.name} usando o link de convite."
        )
    else:
        messages.info(request, f'Você já faz parte da equipe {team.name}.')
    return redirect('clubs:my_teams')


def team_detail(request, club_id, team_id):
    club = get_object_or_404(Club, id=club_id)
    if not club.allow_visitors and not request.user.is_authenticated:
        return redirect('account_login')

    team = get_object_or_404(
        Team.objects.select_related('club', 'department', 'captain').prefetch_related('team_memberships__player'),
        id=team_id, club=club
    )

    base_matches_qs = Match.objects.filter(
        Q(team_a=team) | Q(team_b=team)
    ).exclude(
        friendly_status='declined'
    ).select_related(
        'tournament', 'category', 'team_a', 'team_b', 'winner_team', 'court'
    )

    # Torneios disponíveis para o filtro (inscritos ou com partidas)
    tourn_ids_from_cp = set(
        CategoryPlayer.objects.filter(team=team).values_list('category__tournament_id', flat=True)
    )
    tourn_ids_from_matches = set(
        base_matches_qs.filter(tournament__isnull=False).values_list('tournament_id', flat=True)
    )
    all_tourn_ids = tourn_ids_from_cp | tourn_ids_from_matches
    available_tournaments = list(
        Tournament.objects.filter(id__in=all_tourn_ids, club=club).order_by('-start_date', '-id')
    )
    has_friendlies = base_matches_qs.filter(is_friendly=True).exists()

    selected_scope = (request.GET.get('torneio') or 'todos').strip()
    active_tournament = None

    if selected_scope == 'amistosos':
        filtered_matches_qs = base_matches_qs.filter(is_friendly=True)
        scorers_qs = MatchGoalScorer.objects.filter(team=team, match__is_friendly=True)
        scope_label = "Amistosos"
    elif selected_scope.isdigit():
        tid = int(selected_scope)
        active_tournament = Tournament.objects.filter(id=tid, club=club).first()
        if active_tournament:
            filtered_matches_qs = base_matches_qs.filter(tournament=active_tournament)
            scorers_qs = MatchGoalScorer.objects.filter(team=team, match__tournament=active_tournament)
            scope_label = active_tournament.name
        else:
            selected_scope = 'todos'
            filtered_matches_qs = base_matches_qs
            scorers_qs = MatchGoalScorer.objects.filter(team=team)
            scope_label = "Todas as Competições e Amistosos"
    else:
        selected_scope = 'todos'
        filtered_matches_qs = base_matches_qs
        scorers_qs = MatchGoalScorer.objects.filter(team=team)
        scope_label = "Todas as Competições e Amistosos"

    matches = list(filtered_matches_qs.order_by('-scheduled_datetime', '-id'))

    wins = draws = losses = goals_for = goals_against = 0
    for m in matches:
        if m.status != 'completed':
            continue
        if m.effective_scoring_system == 'direct_score':
            gf = (m.score_a or 0) if m.team_a_id == team.id else (m.score_b or 0)
            ga = (m.score_b or 0) if m.team_a_id == team.id else (m.score_a or 0)
            goals_for += gf
            goals_against += ga
        if m.winner_team_id == team.id:
            wins += 1
        elif m.winner_team_id is not None:
            losses += 1
        else:
            draws += 1

    player_stats = list(
        scorers_qs
        .values('player__id', 'player__name')
        .annotate(
            total_goals=Sum('goals_or_points'),
            total_assists=Sum('assists'),
            total_yellow=Sum('yellow_cards'),
            total_red=Sum('red_cards'),
        )
        .order_by('-total_goals', '-total_assists', 'player__name')
    )

    tournaments = list(
        CategoryPlayer.objects.filter(team=team, payment_status='approved')
        .select_related('category__tournament')
    )

    return render(request, 'team_detail.html', {
        'club': club,
        'team': team,
        'matches': matches,
        'stats': {
            'played': wins + draws + losses,
            'wins': wins,
            'draws': draws,
            'losses': losses,
            'goals_for': goals_for,
            'goals_against': goals_against,
            'goal_difference': goals_for - goals_against,
        },
        'player_stats': player_stats,
        'tournaments': tournaments,
        'available_tournaments': available_tournaments,
        'has_friendlies': has_friendlies,
        'selected_scope': selected_scope,
        'active_tournament': active_tournament,
        'scope_label': scope_label,
        'user_is_captain': _is_captain_of(request.user, team) or _is_club_admin(request.user, club),
    })


@login_required
def friendly_matches(request, club_id=None):
    user = request.user
    my_profiles = list(_user_player_profiles(user))
    my_profile_ids = [p.id for p in my_profiles]

    club_filter = None
    if club_id:
        club_filter = get_object_or_404(Club, id=club_id)

    department_filter = None
    esporte_raw = (request.GET.get('esporte') or request.POST.get('esporte') or '').strip()
    if esporte_raw.isdigit():
        dept_qs = Department.objects.filter(id=int(esporte_raw), is_active=True)
        if club_filter:
            dept_qs = dept_qs.filter(club=club_filter)
        department_filter = dept_qs.select_related('club').first()
        if department_filter and not club_filter:
            club_filter = department_filter.club

    # Descobre todos os clubes com amistosos habilitados nos quais o usuário possui perfil de atleta
    my_club_ids = list({p.club_id for p in my_profiles if p.club_id})
    user_friendly_clubs = list(
        Club.objects.filter(id__in=my_club_ids, allow_friendly_matches=True).order_by('name')
    )
    if request.method == 'GET' and not club_filter and user_friendly_clubs:
        club_filter = user_friendly_clubs[0]

    my_teams_qs = Team.objects.filter(
        Q(captain_id__in=my_profile_ids) | Q(team_memberships__player_id__in=my_profile_ids),
        is_active=True
    ).select_related('club', 'department', 'captain').distinct()

    if club_filter:
        my_teams_qs = my_teams_qs.filter(club=club_filter)

    # Lista de esportes disponíveis para o usuário (para abas/filtro rápido)
    if club_filter:
        available_departments = list(
            Department.objects.filter(club=club_filter, is_active=True).select_related('club').order_by('name')
        )
    else:
        available_departments = list(
            Department.objects.filter(
                is_active=True,
                club_id__in=my_club_ids,
            ).select_related('club').order_by('name')
        )

    # Se entrou em /clubes/amistosos/ sem escolher esporte e o clube possui esportes, seleciona o primeiro do atleta (ou do clube)
    if request.method == 'GET' and club_filter and not department_filter and available_departments:
        my_club_p_for_default = next((p for p in my_profiles if p.club_id == club_filter.id), None)
        preferred_dept_ids = set(my_club_p_for_default.departments.values_list('id', flat=True)) if my_club_p_for_default else set()
        department_filter = next((d for d in available_departments if d.id in preferred_dept_ids), available_departments[0])

    def _redirect_here():
        base_url = reverse('clubs:club_friendlies', args=[club_filter.id]) if club_filter else reverse('clubs:friendly_matches')
        if department_filter:
            return redirect(f"{base_url}?esporte={department_filter.id}")
        return redirect(base_url)

    if department_filter:
        my_teams_qs = my_teams_qs.filter(department=department_filter)

    my_teams_list = list(my_teams_qs)
    my_team_ids = [t.id for t in my_teams_list]
    captained_teams = [t for t in my_teams_list if _is_captain_of(user, t) or _is_club_admin(user, t.club)]

    if request.method == 'POST':
        action = request.POST.get('action')
        redirect_target = _redirect_here()

        if action == 'create_friendly':
            team_a = get_object_or_404(Team, id=request.POST.get('team_a_id'), is_active=True)
            team_b = get_object_or_404(Team, id=request.POST.get('team_b_id'), is_active=True)

            if team_a.id == team_b.id:
                messages.error(request, 'Escolha uma equipe adversária diferente.')
                return redirect_target
            if team_a.club_id != team_b.club_id:
                messages.error(request, 'As duas equipes precisam pertencer ao mesmo clube.')
                return redirect_target
            if team_a.department_id and team_b.department_id and team_a.department_id != team_b.department_id:
                messages.error(request, 'As duas equipes/duplas precisam pertencer ao mesmo esporte.')
                return redirect_target
            if not team_a.club.allow_friendly_matches:
                messages.error(request, 'A seção de amistosos está desativada para este clube.')
                return redirect_target
            if not (_is_captain_of(user, team_a) or _is_club_admin(user, team_a.club)):
                messages.error(request, 'Apenas o capitão pode convidar outra equipe para um amistoso.')
                return redirect_target

            scoring = request.POST.get('scoring_system') or 'direct_score'
            if scoring not in ('direct_score', 'sets_points', 'sets_games'):
                scoring = 'direct_score'

            valid_set_formats = {code for _, opts in Tournament.SET_FORMATS for code, _ in opts}
            raw_set_fmt = (request.POST.get('set_format') or '').strip()
            set_format = raw_set_fmt if (scoring != 'direct_score' and raw_set_fmt in valid_set_formats) else None

            friendly = Match(
                club=team_a.club,
                department=team_a.department or team_b.department,
                is_friendly=True,
                friendly_status='pending_invite',
                invited_by_team=team_a,
                friendly_scoring_system=scoring,
                friendly_set_format=set_format,
                round_number=1,
                phase='Amistoso',
                team_a=team_a,
                team_b=team_b,
                status='pending',
            )

            # Agendamento opcional na criação, se permitido
            date_str = (request.POST.get('date') or '').strip()
            time_str = (request.POST.get('time') or '').strip()
            court_id = request.POST.get('court_id') or None
            if date_str and time_str and court_id and friendly.can_captains_schedule:
                try:
                    dt = timezone.make_aware(datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M"))
                    if dt < timezone.now():
                        messages.error(request, 'Não é possível agendar um amistoso no passado.')
                        return redirect_target
                    court = Court.for_context(
                        team_a.club,
                        department=friendly.department,
                        is_friendly_court=True,
                    ).filter(id=court_id).first()
                    if not court:
                        messages.error(request, 'Este local de jogo não pertence ao esporte selecionado.')
                        return redirect_target
                    has_conflict, conflict_msg = _check_schedule_conflict(court, dt, duration_minutes=90)
                    if has_conflict:
                        messages.error(request, conflict_msg)
                        return redirect_target
                    friendly.proposed_datetime = dt
                    friendly.proposed_court = court
                    friendly.proposed_by = team_a.captain
                    friendly.schedule_status = 'aguardando_adversario'
                except ValueError:
                    messages.error(request, 'Data ou horário inválido.')
                    return redirect_target

            friendly.save()

            _notify_user(
                user, team_b.captain.user if team_b.captain else None,
                f"Convite de Amistoso: {team_a.name} vs {team_b.name}",
                f"O capitão {team_a.captain.name if team_a.captain else team_a.name} convidou sua equipe ({team_b.name}) para um amistoso no clube {team_a.club.name}. Acesse a seção Amistosos para aceitar ou recusar.",
                match=friendly
            )
            messages.success(request, f'Convite de amistoso enviado para {team_b.name}!')
            return redirect_target

        elif action == 'create_friendly_individual':
            target_club = club_filter
            target_dept = department_filter
            if not target_club and target_dept:
                target_club = target_dept.club
            if not target_club:
                club_post_id = request.POST.get('club_id')
                if club_post_id and str(club_post_id).isdigit():
                    target_club = Club.objects.filter(id=int(club_post_id)).first()
            if not target_club:
                messages.error(request, 'Selecione um clube válido para criar o amistoso.')
                return redirect_target
            if not target_club.allow_friendly_matches:
                messages.error(request, 'A seção de amistosos está desativada para este clube.')
                return redirect_target

            player_a = next((p for p in my_profiles if p.club_id == target_club.id), None)
            if not player_a:
                messages.error(request, 'Você precisa ter um perfil de atleta vinculado a este clube para convidar alguém.')
                return redirect_target

            player_b = Player.objects.filter(id=request.POST.get('player_b_id'), club=target_club).select_related('user').first()
            if not player_b:
                messages.error(request, 'Selecione um atleta válido deste clube.')
                return redirect_target
            if player_a.id == player_b.id:
                messages.error(request, 'Escolha um adversário diferente de você mesmo.')
                return redirect_target

            if target_dept:
                player_a.departments.add(target_dept)
                player_b.departments.add(target_dept)

            scoring = request.POST.get('scoring_system') or 'sets_games'
            if scoring not in ('direct_score', 'sets_points', 'sets_games'):
                scoring = 'sets_games'

            valid_set_formats = {code for _, opts in Tournament.SET_FORMATS for code, _ in opts}
            raw_set_fmt = (request.POST.get('set_format') or '').strip()
            set_format = raw_set_fmt if (scoring != 'direct_score' and raw_set_fmt in valid_set_formats) else None

            friendly = Match(
                club=target_club,
                department=target_dept,
                is_friendly=True,
                friendly_status='pending_invite',
                friendly_scoring_system=scoring,
                friendly_set_format=set_format,
                round_number=1,
                phase='Amistoso Individual',
                player_a=player_a,
                player_b=player_b,
                status='pending',
            )

            date_str = (request.POST.get('date') or '').strip()
            time_str = (request.POST.get('time') or '').strip()
            court_id = request.POST.get('court_id') or None
            if date_str and time_str and court_id and friendly.can_captains_schedule:
                try:
                    dt = timezone.make_aware(datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M"))
                    if dt < timezone.now():
                        messages.error(request, 'Não é possível agendar um amistoso no passado.')
                        return redirect_target
                    court = Court.for_context(
                        target_club,
                        department=target_dept,
                        is_friendly_court=True,
                    ).filter(id=court_id).first()
                    if not court:
                        messages.error(request, 'Este local de jogo não pertence ao esporte selecionado.')
                        return redirect_target
                    has_conflict, conflict_msg = _check_schedule_conflict(court, dt, duration_minutes=90)
                    if has_conflict:
                        messages.error(request, conflict_msg)
                        return redirect_target
                    friendly.proposed_datetime = dt
                    friendly.proposed_court = court
                    friendly.proposed_by = player_a
                    friendly.schedule_status = 'aguardando_adversario'
                except ValueError:
                    messages.error(request, 'Data ou horário inválido.')
                    return redirect_target

            friendly.save()

            _notify_user(
                user, player_b.user,
                f"Convite de Amistoso: {player_a.name} vs {player_b.name}",
                f"{player_a.name} convidou você para um amistoso individual"
                f"{(' de ' + target_dept.name) if target_dept else ''} no clube {target_club.name}. "
                f"Acesse a seção Amistosos para aceitar ou recusar.",
                match=friendly
            )
            messages.success(request, f'Convite de amistoso enviado para {player_b.name}!')
            return redirect_target

        elif action in ('accept_friendly', 'decline_friendly'):
            match = get_object_or_404(
                Match.objects.select_related('club', 'department', 'team_a__captain__user', 'team_b__captain__user', 'player_a__user', 'player_b__user'),
                id=request.POST.get('match_id'),
                is_friendly=True,
            )
            is_opp_captain = match.team_b and _is_captain_of(user, match.team_b)
            is_opp_player = (not match.team_b_id) and match.player_b and match.player_b.user_id == user.id
            if not (is_opp_captain or is_opp_player or _is_club_admin(user, match.effective_club)):
                messages.error(request, 'Apenas o convidado (atleta ou capitão) pode responder ao convite.')
                return redirect_target

            inviter_user = (
                match.team_a.captain.user if (match.team_a and match.team_a.captain)
                else (match.player_a.user if match.player_a else None)
            )
            if action == 'accept_friendly':
                match.friendly_status = 'accepted'
                schedule_conflict_warn = None
                if match.proposed_datetime and match.proposed_court and match.can_captains_schedule:
                    has_conflict, conflict_msg = _check_schedule_conflict(
                        match.proposed_court, match.proposed_datetime, duration_minutes=90, exclude_match_id=match.id
                    )
                    if has_conflict:
                        match.proposed_datetime = None
                        match.proposed_court = None
                        match.proposed_by = None
                        match.schedule_status = 'unagendado'
                        schedule_conflict_warn = (
                            f'Convite aceito! Porém o horário sugerido já foi ocupado ({conflict_msg}). '
                            f'Por favor, proponham uma nova data/horário.'
                        )
                    else:
                        match.scheduled_datetime = match.proposed_datetime
                        match.court = match.proposed_court
                        match.schedule_status = 'agendado'
                match.save()
                _notify_user(
                    user, inviter_user,
                    f"Amistoso Aceito: {match.participant_a_name} vs {match.participant_b_name}",
                    f"{match.participant_b_name} aceitou o convite de amistoso!",
                    match=match
                )
                if schedule_conflict_warn:
                    messages.warning(request, schedule_conflict_warn)
                else:
                    messages.success(request, 'Convite de amistoso aceito!')
            else:
                match.friendly_status = 'declined'
                match.status = 'cancelled'
                match.save()
                _notify_user(
                    user, inviter_user,
                    f"Amistoso Recusado: {match.participant_a_name} vs {match.participant_b_name}",
                    f"{match.participant_b_name} recusou o convite de amistoso.",
                    match=match
                )
                messages.info(request, 'Convite de amistoso recusado.')
            return redirect_target

    # Lista de amistosos das equipes ou individuais do usuário (ou do clube/esporte selecionado)
    if club_filter and _is_club_admin(user, club_filter):
        friendlies_qs = Match.objects.filter(is_friendly=True, club=club_filter)
    else:
        friendlies_qs = Match.objects.filter(
            is_friendly=True
        ).filter(
            Q(team_a_id__in=my_team_ids)
            | Q(team_b_id__in=my_team_ids)
            | Q(player_a_id__in=my_profile_ids)
            | Q(player_b_id__in=my_profile_ids)
        )
        if club_filter:
            friendlies_qs = friendlies_qs.filter(club=club_filter)

    if department_filter:
        friendlies_qs = friendlies_qs.filter(
            Q(department=department_filter)
            | Q(department__isnull=True, team_a__department=department_filter)
            | Q(department__isnull=True, team_b__department=department_filter)
        )

    friendlies = list(
        friendlies_qs.select_related(
            'club', 'department', 'team_a__captain', 'team_b__captain',
            'player_a__user', 'player_b__user',
            'court', 'proposed_court', 'winner_team', 'winner', 'proposed_by', 'reported_by'
        ).prefetch_related('goal_scorers__player', 'goal_scorers__team').order_by('-id')
    )

    for m in friendlies:
        is_cap, my_t, opp_t, my_cap_p = _is_match_captain(user, m)
        is_adm = _is_club_admin(user, m.effective_club)
        m.user_is_captain = is_cap
        m.user_is_admin = is_adm
        is_invited_target = (
            (m.team_b and _is_captain_of(user, m.team_b))
            or ((not m.team_b_id) and m.player_b and m.player_b.user_id == user.id)
        )
        m.user_can_accept_invite = (
            m.friendly_status == 'pending_invite' and (is_invited_target or is_adm)
        )
        m.user_can_schedule = (
            m.friendly_status == 'accepted' and m.status == 'pending' and
            (is_adm or (is_cap and m.can_captains_schedule))
        )
        m.user_can_accept_schedule = (
            m.friendly_status == 'accepted' and m.schedule_status == 'aguardando_adversario' and
            (is_adm or (is_cap and m.can_captains_schedule and m.proposed_by_id != (my_cap_p.id if my_cap_p else None)))
        )
        m.user_can_report_result = (
            m.friendly_status == 'accepted' and m.status == 'pending' and
            m.result_status in ('unreported', 'rejected') and
            (is_adm or (is_cap and m.can_captains_report_result))
        )
        m.user_can_approve_result = (
            m.friendly_status == 'accepted' and m.result_status == 'pending_approval' and
            (is_adm or (is_cap and m.can_captains_report_result and m.reported_by_id != (my_cap_p.id if my_cap_p else None)))
        )
        m.available_courts = list(
            Court.for_context(m.effective_club, department=m.effective_department, is_friendly_court=True)
        )

    # Equipes disponíveis para convidar por clube (e segregadas pelo esporte selecionado)
    eligible_clubs = [club_filter] if club_filter else list(Club.objects.filter(id__in=[t.club_id for t in captained_teams], allow_friendly_matches=True))
    opponent_teams_qs = Team.objects.filter(club__in=eligible_clubs, is_active=True)
    if department_filter:
        opponent_teams_qs = opponent_teams_qs.filter(department=department_filter)
    opponent_teams = list(
        opponent_teams_qs
        .select_related('club', 'department', 'captain')
        .order_by('club__name', 'name')
    )
    if club_filter and department_filter:
        courts = list(Court.for_context(club_filter, department=department_filter, is_friendly_court=True).select_related('club', 'department'))
    else:
        courts = list(Court.objects.filter(club__in=eligible_clubs, is_friendly_court=True).select_related('club', 'department'))

    # Jogos coletivos/duplas de torneios onde o ADM liberou agendamento ou lançamento pelo capitão
    seasonal_qs = Match.objects.filter(
        is_friendly=False,
        tournament__is_active=True,
        tournament__is_finished=False,
    ).filter(
        Q(tournament__allow_player_scheduling=True) | Q(tournament__allow_player_results=True)
    ).filter(
        Q(team_a__captain_id__in=my_profile_ids) | Q(team_b__captain_id__in=my_profile_ids)
    )
    if club_filter:
        seasonal_qs = seasonal_qs.filter(tournament__club=club_filter)
    if department_filter:
        seasonal_qs = seasonal_qs.filter(
            Q(tournament__department=department_filter) | Q(department=department_filter)
        )
    seasonal_team_matches = list(
        seasonal_qs.select_related(
            'tournament', 'tournament__club', 'tournament__department', 'category',
            'team_a__captain', 'team_b__captain',
            'court', 'proposed_court', 'winner_team', 'proposed_by', 'reported_by'
        ).order_by('round_number', 'id')
    )

    for m in seasonal_team_matches:
        is_cap, my_t, opp_t, my_cap_p = _is_match_captain(user, m)
        is_adm = _is_club_admin(user, m.effective_club)
        m.user_can_schedule = m.status == 'pending' and (is_adm or (is_cap and m.can_captains_schedule))
        m.user_can_accept_schedule = (
            m.schedule_status == 'aguardando_adversario' and
            (is_adm or (is_cap and m.can_captains_schedule and m.proposed_by_id != (my_cap_p.id if my_cap_p else None)))
        )
        m.user_can_report_result = (
            m.status == 'pending' and m.result_status in ('unreported', 'rejected') and
            (is_adm or (is_cap and m.can_captains_report_result))
        )
        m.user_can_approve_result = (
            m.result_status == 'pending_approval' and
            (is_adm or (is_cap and m.can_captains_report_result and m.reported_by_id != (my_cap_p.id if my_cap_p else None)))
        )
        m.available_courts = list(
            Court.for_context(m.effective_club, department=m.effective_department, is_ranking_court=True)
        )

    eff_sport_type = department_filter.effective_sport_type if department_filter else 'individual'
    allowed_scoring_systems = (
        department_filter.allowed_scoring_systems
        if department_filter
        else [
            ('sets_games', 'Sets com Games'),
            ('sets_points', 'Sets por Pontos'),
            ('direct_score', 'Placar Direto (Gols / Pontos)'),
        ]
    )
    default_scoring = allowed_scoring_systems[0][0]

    # Suporte a Amistosos Individuais (Simples) em esportes individuais/mistos ou clubes sem divisão de esportes
    is_individual_sport = bool(
        club_filter and eff_sport_type in ('individual', 'both')
    )
    my_club_player = next((p for p in my_profiles if club_filter and p.club_id == club_filter.id), None)
    sport_athletes = []
    if is_individual_sport and club_filter and club_filter.allow_friendly_matches:
        athletes_qs = Player.for_department(club_filter, department_filter).exclude(
            name__icontains='bye'
        ).exclude(name__icontains='folga')
        if my_club_player:
            athletes_qs = athletes_qs.exclude(id=my_club_player.id)
        sport_athletes = list(athletes_qs)

    can_create_individual = bool(is_individual_sport and club_filter and club_filter.allow_friendly_matches and my_club_player)
    can_create_team = bool(captained_teams and (not club_filter or club_filter.allow_friendly_matches))
    default_modality = 'simples' if can_create_individual else 'duplas'

    return render(request, 'friendly_matches.html', {
        'club': club_filter,
        'department': department_filter,
        'user_friendly_clubs': user_friendly_clubs,
        'available_departments': available_departments,
        'default_scoring': default_scoring,
        'allowed_scoring_systems': allowed_scoring_systems,
        'set_format_groups': Tournament.SET_FORMATS,
        'is_individual_sport': is_individual_sport,
        'my_club_player': my_club_player,
        'sport_athletes': sport_athletes,
        'can_create_individual': can_create_individual,
        'can_create_team': can_create_team,
        'default_modality': default_modality,
        'captained_teams': captained_teams,
        'opponent_teams': opponent_teams,
        'courts': courts,
        'friendlies': friendlies,
        'seasonal_team_matches': seasonal_team_matches,
    })


@login_required
def team_match_schedule_action(request, match_id):
    """
    Ações de agendamento de partida coletiva (Amistoso ou Torneio Sazonal Coletivo).
    Respeita estritamente as regras:
    - Torneio Eliminatório: allow_player_scheduling=False (apenas ADM).
    - Torneio Sazonal Coletivo: conforme flag tournament.allow_player_scheduling.
    - Amistoso: conforme flag department/club allow_friendly_scheduling.
    """
    if request.method != 'POST':
        return redirect('clubs:friendly_matches')

    match = get_object_or_404(
        Match.objects.select_related(
            'tournament__club', 'club', 'department',
            'team_a__captain__user', 'team_b__captain__user',
            'player_a__user', 'player_b__user',
        ),
        id=match_id
    )
    next_url = request.POST.get('next') or 'clubs:friendly_matches'
    user = request.user
    is_cap, my_team, opp_team, my_cap_player = _is_match_captain(user, match)
    is_adm = _is_club_admin(user, match.effective_club)

    if not (is_adm or (is_cap and match.can_captains_schedule)):
        messages.error(request, 'Agendamento pelo capitão não está habilitado para esta partida.')
        return redirect(next_url)

    action = request.POST.get('action')

    if action == 'propose_schedule':
        date_str = (request.POST.get('date') or '').strip()
        time_str = (request.POST.get('time') or '').strip()
        court_id = request.POST.get('court_id')
        try:
            scheduled_dt = timezone.make_aware(datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M"))
        except ValueError:
            messages.error(request, 'Data ou horário inválido.')
            return redirect(next_url)

        if scheduled_dt < timezone.now():
            messages.error(request, 'Não é possível agendar uma partida no passado.')
            return redirect(next_url)

        club_obj = match.effective_club
        allowed_courts = Court.for_context(club_obj, department=match.effective_department)
        court = allowed_courts.filter(id=court_id).first()
        if not court:
            messages.error(request, 'Este local de jogo não pertence ao esporte desta partida.')
            return redirect(next_url)

        # Valida conflito de quadra (jogos de torneio + amistosos + propostas pendentes)
        duration = match.tournament.match_duration if match.tournament and match.tournament.match_duration else 90
        has_conflict, conflict_msg = _check_schedule_conflict(
            court, scheduled_dt, duration_minutes=duration, exclude_match_id=match.id
        )
        if has_conflict:
            messages.error(request, conflict_msg)
            return redirect(next_url)

        if is_adm and not is_cap:
            match.court = court
            match.scheduled_datetime = scheduled_dt
            match.schedule_status = 'agendado'
            match.save()
            messages.success(request, 'Horário oficial definido pelo administrador!')
        else:
            match.proposed_court = court
            match.proposed_datetime = scheduled_dt
            match.proposed_by = my_cap_player
            match.schedule_status = 'aguardando_adversario'
            match.save()
            _notify_user(
                user, _opponent_user_for_match(match, my_cap_player, opp_team),
                f"Proposta de Horário: {match.participant_a_name} vs {match.participant_b_name}",
                f"{_actor_label_for_match(my_team, my_cap_player)} propôs o jogo para {scheduled_dt.strftime('%d/%m/%Y às %H:%M')} em {court.name}. Acesse para aceitar ou recusar.",
                match=match
            )
            messages.success(request, 'Proposta de horário enviada ao adversário!')

    elif action == 'accept_schedule':
        if match.schedule_status != 'aguardando_adversario' or not match.proposed_datetime:
            messages.error(request, 'Não há proposta de agendamento pendente.')
            return redirect(next_url)
        if not is_adm and match.proposed_by_id == (my_cap_player.id if my_cap_player else None):
            messages.error(request, 'Aguarde o adversário confirmar sua proposta.')
            return redirect(next_url)

        duration = match.tournament.match_duration if match.tournament and match.tournament.match_duration else 90
        has_conflict, conflict_msg = _check_schedule_conflict(
            match.proposed_court, match.proposed_datetime, duration_minutes=duration, exclude_match_id=match.id
        )
        if has_conflict:
            messages.error(request, conflict_msg)
            return redirect(next_url)

        match.scheduled_datetime = match.proposed_datetime
        match.court = match.proposed_court
        match.schedule_status = 'agendado'
        match.save()
        _notify_user(
            user, match.proposed_by.user if match.proposed_by else None,
            f"Agendamento Confirmado: {match.participant_a_name} vs {match.participant_b_name}",
            f"O agendamento em {match.court.name if match.court else ''} no dia {timezone.localtime(match.scheduled_datetime).strftime('%d/%m/%Y às %H:%M')} foi confirmado!",
            match=match
        )
        messages.success(request, 'Agendamento confirmado com sucesso!')

    elif action == 'decline_schedule':
        match.proposed_datetime = None
        match.proposed_court = None
        match.proposed_by = None
        match.schedule_status = 'unagendado'
        match.save()
        messages.info(request, 'Proposta de agendamento recusada.')

    return redirect(next_url)


@login_required
def team_match_result_action(request, match_id):
    """
    Lançamento e aprovação mútua de resultados para partidas coletivas
    (Torneios Sazonais Coletivos quando liberado pelo ADM, e Amistosos quando liberado).
    Suporta Placar Direto (gols/pontos, prorrogação, pênaltis), Sets por Pontos (vôlei) e W.O.
    """
    if request.method != 'POST':
        return redirect('clubs:friendly_matches')

    match = get_object_or_404(
        Match.objects.select_related(
            'tournament__club', 'club', 'department',
            'team_a__captain__user', 'team_b__captain__user',
            'player_a__user', 'player_b__user',
        ),
        id=match_id
    )
    next_url = request.POST.get('next') or 'clubs:friendly_matches'
    user = request.user
    is_cap, my_team, opp_team, my_cap_player = _is_match_captain(user, match)
    is_adm = _is_club_admin(user, match.effective_club)

    if not (is_adm or (is_cap and match.can_captains_report_result)):
        messages.error(request, 'Lançamento de resultado pelo capitão não está habilitado para esta partida.')
        return redirect(next_url)

    action = request.POST.get('action')
    scoring = match.effective_scoring_system

    def _to_int(val):
        val = (val or '').strip()
        return int(val) if val.isdigit() else None

    if action == 'report_result':
        payload = {'scoring_system': scoring}
        wo_team = request.POST.get('wo_team') or ''
        payload['wo_a'] = (wo_team == 'a')
        payload['wo_b'] = (wo_team == 'b')

        if scoring == 'direct_score':
            payload['score_a'] = _to_int(request.POST.get('score_a'))
            payload['score_b'] = _to_int(request.POST.get('score_b'))
            payload['extra_time'] = request.POST.get('extra_time') == 'on'
            payload['penalties_a'] = _to_int(request.POST.get('penalties_a'))
            payload['penalties_b'] = _to_int(request.POST.get('penalties_b'))
            if not payload['wo_a'] and not payload['wo_b'] and (payload['score_a'] is None or payload['score_b'] is None):
                messages.error(request, 'Informe o placar das duas equipes ou selecione W.O.')
                return redirect(next_url)
        else:
            sets_a = 0
            sets_b = 0
            for idx in range(1, 6):
                va = _to_int(request.POST.get(f'set{idx}_a'))
                vb = _to_int(request.POST.get(f'set{idx}_b'))
                payload[f'set{idx}_a'] = va
                payload[f'set{idx}_b'] = vb
                if va is not None and vb is not None:
                    if va > vb:
                        sets_a += 1
                    elif vb > va:
                        sets_b += 1
            payload['sets_a'] = sets_a
            payload['sets_b'] = sets_b
            has_any_set = any(payload[f'set{i}_a'] is not None and payload[f'set{i}_b'] is not None for i in range(1, 6))
            if not payload['wo_a'] and not payload['wo_b'] and not has_any_set:
                messages.error(request, 'Informe ao menos um set ou selecione W.O.')
                return redirect(next_url)

        # Súmula opcional de artilheiros/pontuadores
        scorer_player_id = _to_int(request.POST.get('scorer_player_id'))
        scorer_goals = _to_int(request.POST.get('scorer_goals'))
        if scorer_player_id and scorer_goals and scorer_goals > 0:
            payload['scorers'] = [{'player_id': scorer_player_id, 'goals': scorer_goals}]

        if is_adm and not is_cap:
            _apply_team_result_payload(match, payload)
            match.result_status = 'approved'
            match.proposed_result_json = payload
            match.save()
            messages.success(request, 'Resultado oficial salvo pelo administrador!')
        else:
            match.proposed_result_json = payload
            match.result_status = 'pending_approval'
            match.reported_by = my_cap_player
            match.save()
            summary = match.proposed_result_summary
            summary_txt = f" — {summary['inline_text']}" if summary else ""
            _notify_user(
                user, _opponent_user_for_match(match, my_cap_player, opp_team),
                f"Resultado Proposto: {match.participant_a_name} vs {match.participant_b_name}",
                f"{_actor_label_for_match(my_team, my_cap_player)} lançou o resultado da partida{summary_txt}. Acesse para aprovar ou contestar.",
                match=match
            )
            messages.success(request, 'Resultado enviado! Aguardando aprovação do adversário.')

    elif action == 'approve_result':
        if match.result_status != 'pending_approval' or not match.proposed_result_json:
            messages.error(request, 'Não há resultado aguardando aprovação.')
            return redirect(next_url)
        if not is_adm and match.reported_by_id == (my_cap_player.id if my_cap_player else None):
            messages.error(request, 'Aguarde o capitão adversário aprovar o resultado enviado.')
            return redirect(next_url)

        _apply_team_result_payload(match, match.proposed_result_json)
        match.result_status = 'approved'
        match.save()
        _notify_user(
            user, match.reported_by.user if match.reported_by else None,
            f"Resultado Aprovado: {match.participant_a_name} vs {match.participant_b_name}",
            f"O resultado ({match.score_display}) foi aprovado e a partida foi finalizada!",
            match=match
        )
        messages.success(request, 'Resultado aprovado e partida finalizada!')

    elif action == 'reject_result':
        if match.result_status != 'pending_approval':
            messages.error(request, 'Não há resultado pendente para recusar.')
            return redirect(next_url)
        match.result_status = 'rejected'
        match.proposed_result_json = None
        match.save()
        _notify_user(
            user, match.reported_by.user if match.reported_by else None,
            f"Resultado Contestado: {match.participant_a_name} vs {match.participant_b_name}",
            "O capitão adversário contestou o placar lançado. Por favor, verifiquem e lancem novamente.",
            match=match
        )
        messages.info(request, 'Resultado contestado. O capitão poderá lançar um novo placar.')

    return redirect(next_url)


def _apply_team_result_payload(match, payload):
    match.wo_a = bool(payload.get('wo_a'))
    match.wo_b = bool(payload.get('wo_b'))
    if payload.get('scoring_system') == 'direct_score':
        match.score_a = payload.get('score_a')
        match.score_b = payload.get('score_b')
        match.extra_time = bool(payload.get('extra_time'))
        match.penalties_a = payload.get('penalties_a')
        match.penalties_b = payload.get('penalties_b')
    else:
        for idx in range(1, 6):
            setattr(match, f'set{idx}_a', payload.get(f'set{idx}_a'))
            setattr(match, f'set{idx}_b', payload.get(f'set{idx}_b'))

    scorers = payload.get('scorers') or []
    for s in scorers:
        pid = s.get('player_id')
        goals = s.get('goals') or 0
        if pid and goals > 0:
            membership = TeamMember.objects.filter(
                player_id=pid,
                team_id__in=[tid for tid in (match.team_a_id, match.team_b_id) if tid]
            ).first()
            if membership:
                MatchGoalScorer.objects.create(
                    match=match,
                    team=membership.team,
                    player=membership.player,
                    goals_or_points=goals,
                )
