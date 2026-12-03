from django.shortcuts import render, get_object_or_404, redirect
from django.http import FileResponse, Http404
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.utils import timezone
import datetime
from .models import Club, Match
import os

def club_list(request):
    clubs = Club.objects.filter(is_visible=True).order_by('name')
    return render(request, 'club_list.html', {'clubs': clubs})


@login_required
def my_clubs(request):
    """Lista apenas os clubes onde o usuário tem um perfil de Player vinculado."""
    user_clubs = Club.objects.filter(
        players__user=request.user,
        is_visible=True
    ).distinct().order_by('name')

    return render(request, 'my_clubs.html', {'clubs': user_clubs})


def _check_club_access(request, club):
    """
    Retorna None se o acesso é permitido, ou um HttpResponse de acesso negado.
    Regra: se allow_visitors=False, exige login + vínculo (Player ou Admin ou Superuser).
    """
    if club.allow_visitors:
        return None  # acesso livre

    # Clube privado
    if not request.user.is_authenticated:
        return render(request, 'club_access_denied.html', {'club': club})

    # Verifica vínculo
    is_member = request.user.player_profiles.filter(club=club).exists()
    is_admin = request.user.managed_clubs.filter(id=club.id).exists()
    if not is_member and not is_admin and not request.user.is_superuser:
        return render(request, 'club_access_denied.html', {'club': club})

    return None  # acesso permitido

@xframe_options_sameorigin
def club_detail(request, club_id):
    club = get_object_or_404(Club, id=club_id)

    # Controle de acesso
    denied = _check_club_access(request, club)
    if denied:
        return denied

    rankings  = club.tournaments.filter(is_active=True, tournament_type='ranking')
    knockouts = club.tournaments.filter(is_active=True, tournament_type='knockout')

    departments = None
    if club.has_departments:
        departments = club.departments.filter(is_active=True)

    # Verifica se o usuário logado tem vínculo com o clube (para exibir botão Painel do Atleta)
    user_is_member = (
        request.user.is_authenticated and
        request.user.player_profiles.filter(club=club).exists()
    )

    return render(request, 'club_detail.html', {
        'club': club,
        'rankings': rankings,
        'knockouts': knockouts,
        'departments': departments,
        'user_is_member': user_is_member,
    })

@xframe_options_sameorigin
def department_detail(request, club_id, department_id):
    club = get_object_or_404(Club, id=club_id)
    denied = _check_club_access(request, club)
    if denied:
        return denied
    department = get_object_or_404(club.departments, id=department_id, is_active=True)
    rankings  = department.tournaments.filter(is_active=True, tournament_type='ranking')
    knockouts = department.tournaments.filter(is_active=True, tournament_type='knockout')
    return render(request, 'department_detail.html', {
        'club': club,
        'department': department,
        'rankings': rankings,
        'knockouts': knockouts,
    })

def ranking_detail(request, club_id, ranking_id):
    club    = get_object_or_404(Club, id=club_id)
    denied = _check_club_access(request, club)
    if denied:
        return denied
    ranking = get_object_or_404(club.tournaments, id=ranking_id, tournament_type='ranking', is_active=True)

    categories = ranking.categories.all()

    data = {}
    for cat in categories:
        players = cat.players.exclude(Q(player__name__icontains='bye') | Q(player__name__icontains='folga'))
        matches = cat.matches.all().order_by('round_number')

        rounds_dict = {}
        for m in matches:
            if m.round_number not in rounds_dict:
                rounds_dict[m.round_number] = []
            rounds_dict[m.round_number].append(m)

        data[cat] = {
            'players': players,
            'rounds': rounds_dict
        }

    return render(request, 'ranking_detail.html', {'club': club, 'ranking': ranking, 'data': data})


# ── Torneios Eliminatórios ─────────────────────────────────────────────────────

def knockout_detail(request, club_id, tournament_id):
    """Página principal do torneio eliminatório — exibe os cards de categorias."""
    from .models import Match, CategoryPlayer
    club       = get_object_or_404(Club, id=club_id)
    denied = _check_club_access(request, club)
    if denied:
        return denied
    tournament = get_object_or_404(club.tournaments, id=tournament_id, tournament_type='knockout', is_active=True)
    categories = tournament.categories.all()
    
    # Busca todos os jogos agendados do torneio inteiro
    scheduled_matches = list(Match.objects.filter(tournament=tournament, schedule_status='agendado').order_by('scheduled_datetime', 'court_id'))
    
    # Calcula os match_numbers baseado nas chaves
    all_tourn_matches = list(Match.objects.filter(tournament=tournament).order_by('category_id', 'round_number', 'position_in_bracket'))
    match_counter_by_cat = {}
    match_number_map = {}
    for m in all_tourn_matches:
        if m.category_id not in match_counter_by_cat:
            match_counter_by_cat[m.category_id] = 1
        match_number_map[m.id] = match_counter_by_cat[m.category_id]
        match_counter_by_cat[m.category_id] += 1
        
    for sm in scheduled_matches:
        sm.match_number = match_number_map.get(sm.id, sm.id)
    
    # Busca todos os atletas inscritos no torneio
    all_participants = CategoryPlayer.objects.filter(category__tournament=tournament).select_related('player', 'category').order_by('player__name')
    
    return render(request, 'knockout_detail.html', {
        'club':       club,
        'tournament': tournament,
        'categories': categories,
        'scheduled_matches': scheduled_matches,
        'all_participants': all_participants,
    })


def knockout_bracket(request, club_id, tournament_id, category_id):
    """Página de visualização do chaveamento de uma categoria no formato TC22A."""
    club       = get_object_or_404(Club, id=club_id)
    denied = _check_club_access(request, club)
    if denied:
        return denied
    tournament = get_object_or_404(club.tournaments, id=tournament_id, tournament_type='knockout', is_active=True)
    category   = get_object_or_404(tournament.categories, id=category_id)

    all_matches = list(Match.objects.filter(category=category, tournament=tournament)
                       .select_related('player_a', 'player_b', 'winner')
                       .order_by('round_number', 'position_in_bracket'))

    match_by_id = {}
    children_by_next_match = {}
    rounds_dict = {}

    # Label (Chaves) - Opcional, caso number_of_brackets seja adicionado no futuro
    num_brackets = getattr(tournament, 'number_of_brackets', 1)
    if num_brackets > 1:
        r1_matches = [m for m in all_matches if m.round_number == 1]
        total_r1 = len(r1_matches)
        if total_r1 > 0:
            matches_per_bracket = total_r1 // num_brackets
            if matches_per_bracket > 0:
                for m in r1_matches:
                    idx = m.position_in_bracket - 1
                    if idx % matches_per_bracket == 0:
                        m.bracket_label = f"Chave { (idx // matches_per_bracket) + 1 }"

    match_counter = 1
    for m in all_matches:
        m.match_number = match_counter
        match_by_id[m.id] = m
        match_counter += 1
        
        if m.next_match_id:
            if m.next_match_id not in children_by_next_match:
                children_by_next_match[m.next_match_id] = []
            children_by_next_match[m.next_match_id].append(m)
            
        if m.round_number not in rounds_dict:
            rounds_dict[m.round_number] = []
        rounds_dict[m.round_number].append(m)

    for m in all_matches:
        m.prev_match_a = None
        m.prev_match_b = None
        if m.id in children_by_next_match:
            for prev in children_by_next_match[m.id]:
                if prev.position_in_bracket % 2 != 0:
                    m.prev_match_a = prev
                else:
                    m.prev_match_b = prev

    max_rounds = max(rounds_dict.keys()) if rounds_dict else 1

    def get_phase_points(round_num):
        if not getattr(tournament, 'use_points_by_round', False):
            return None
        rounds_left = max_rounds - round_num
        if rounds_left == 0:
            pts = tournament.pts_campeon or tournament.pts_final_winner or tournament.pts_final_participant
        elif rounds_left == 1:
            pts = tournament.pts_semi_winner or tournament.pts_semi_participant
        elif rounds_left == 2:
            pts = tournament.pts_quartas_winner or tournament.pts_quartas_participant
        elif rounds_left == 3:
            pts = (
                tournament.pts_oitavas_winner
                or tournament.pts_oitavas_participant
                or tournament.pts_round16_winner
                or tournament.pts_round16_participant
            )
        elif rounds_left == 4:
            pts = tournament.pts_round32_winner or tournament.pts_round32_participant
        elif rounds_left == 5:
            pts = tournament.pts_round64_winner or tournament.pts_round64_participant
        else:
            pts = None
        return pts if pts else None

    rounds_list = []
    for round_num in sorted(rounds_dict.keys()):
        matches = rounds_dict[round_num]
        rounds_list.append({
            'round_num': round_num,
            'phase': matches[0].phase if matches else f'Rodada {round_num}',
            'points': get_phase_points(round_num),
            'matches': matches,
        })

    brackets_list = []
    if all_matches:
        brackets_list.append({
            'name': category.name,
            'rounds': rounds_dict,
            'rounds_list': rounds_list,
        })

    scheduled_matches = list(Match.objects.filter(category=category, schedule_status='agendado').order_by('scheduled_datetime'))

    return render(request, 'knockout_bracket.html', {
        'club':       club,
        'tournament': tournament,
        'category':   category,
        'brackets':   brackets_list,
        'scheduled_matches': scheduled_matches,
    })

def knockout_general_ranking(request, club_id):
    club = get_object_or_404(Club, id=club_id)
    from .models import Category, CategoryPlayer
    from django.db.models import Count, Sum
    
    categories_names = list(Category.objects.filter(
        tournament__club=club, 
        tournament__tournament_type='knockout', 
        tournament__is_active=True
    ).values_list('name', flat=True).distinct().order_by('name'))
    
    selected_category = request.GET.get('categoria')
    if not selected_category and categories_names:
        selected_category = categories_names[0]
        
    category_counts = CategoryPlayer.objects.filter(
        category__tournament__club=club,
        category__tournament__tournament_type='knockout',
        category__tournament__is_active=True,
        category__tournament__is_finished=True
    ).values('category__name').annotate(player_count=Count('player', distinct=True))
    cat_counts_dict = {item['category__name']: item['player_count'] for item in category_counts}
    
    categories_with_counts = []
    for name in categories_names:
        categories_with_counts.append({
            'name': name,
            'count': cat_counts_dict.get(name, 0)
        })
        
    ranking_data = []
    if selected_category:
        ranking_data = CategoryPlayer.objects.filter(
            category__tournament__club=club,
            category__tournament__tournament_type='knockout',
            category__name=selected_category,
            category__tournament__is_active=True,
            category__tournament__is_finished=True
        ).values(
            'player__name', 'player__id'
        ).annotate(
            total_points=Sum('points'),
            total_matches=Sum('matches_played'),
            total_wins=Sum('wins'),
            total_losses=Sum('losses')
        ).order_by('-total_points', '-total_wins', 'total_matches')
        
    return render(request, 'knockout_general_ranking.html', {
        'club': club,
        'categories': categories_with_counts,
        'selected_category': selected_category,
        'ranking_data': ranking_data,
    })


def download_knockout_template(request):
    """Serve a planilha modelo para download."""
    from django.conf import settings
    filepath = os.path.join(settings.STATIC_ROOT or settings.STATICFILES_DIRS[0], 'planilha_torneio.xlsx')
    # Fallback: busca relativo à raiz do projeto
    if not os.path.exists(filepath):
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        filepath = os.path.join(base, 'static', 'planilha_torneio.xlsx')
    if not os.path.exists(filepath):
        raise Http404("Planilha modelo não encontrada.")
    return FileResponse(open(filepath, 'rb'), as_attachment=True, filename='planilha_torneio.xlsx')

from django.contrib import messages
from django.shortcuts import redirect
from .scheduling import generate_knockout_schedule
from django.contrib.admin.views.decorators import staff_member_required

@staff_member_required
def generate_schedule_view(request, club_id, tournament_id):
    if request.method == 'POST':
        success, msg = generate_knockout_schedule(tournament_id)
        if success:
            messages.success(request, msg)
        else:
            messages.error(request, msg)
    return redirect('clubs:knockout_detail', club_id=club_id, tournament_id=tournament_id)

def knockout_schedule_print(request, club_id, tournament_id):
    """View read-only para impressão da programação do torneio."""
    from .models import Match, CategoryPlayer, Club
    club       = get_object_or_404(Club, id=club_id)
    tournament = get_object_or_404(club.tournaments, id=tournament_id, tournament_type='knockout', is_active=True)

    if tournament.hide_schedule:
        return redirect('clubs:knockout_detail', club_id=club.id, tournament_id=tournament.id)
    
    # Busca todos os jogos agendados
    scheduled_matches = list(Match.objects.filter(tournament=tournament, schedule_status='agendado').order_by('scheduled_datetime', 'court_id'))
    
    # Calcula os match_numbers
    all_tourn_matches = list(Match.objects.filter(tournament=tournament).order_by('category_id', 'round_number', 'position_in_bracket'))
    match_counter_by_cat = {}
    match_number_map = {}
    for m in all_tourn_matches:
        if m.category_id not in match_counter_by_cat:
            match_counter_by_cat[m.category_id] = 1
        match_number_map[m.id] = match_counter_by_cat[m.category_id]
        match_counter_by_cat[m.category_id] += 1
        
    for sm in scheduled_matches:
        sm.match_number = match_number_map.get(sm.id, sm.id)
        
    return render(request, 'knockout_schedule_print.html', {
        'club': club,
        'tournament': tournament,
        'scheduled_matches': scheduled_matches,
        'total_matches': len(scheduled_matches),
    })

def knockout_bracket_print(request, club_id, tournament_id, category_id):
    """View read-only para impressão do chaveamento de uma categoria."""
    from .models import Club, Match
    club       = get_object_or_404(Club, id=club_id)
    tournament = get_object_or_404(club.tournaments, id=tournament_id, tournament_type='knockout', is_active=True)
    category   = get_object_or_404(tournament.categories, id=category_id)

    if tournament.hide_brackets:
        return redirect('clubs:knockout_bracket', club_id=club.id, tournament_id=tournament.id, category_id=category.id)

    all_matches = list(Match.objects.filter(category=category, tournament=tournament)
                       .select_related('player_a', 'player_b', 'winner')
                       .order_by('round_number', 'position_in_bracket'))

    match_by_id = {}
    children_by_next_match = {}
    rounds_dict = {}

    num_brackets = getattr(tournament, 'number_of_brackets', 1)
    if num_brackets > 1:
        r1_matches = [m for m in all_matches if m.round_number == 1]
        total_r1 = len(r1_matches)
        if total_r1 > 0:
            matches_per_bracket = total_r1 // num_brackets
            if matches_per_bracket > 0:
                for m in r1_matches:
                    idx = m.position_in_bracket - 1
                    if idx % matches_per_bracket == 0:
                        m.bracket_label = f"Chave { (idx // matches_per_bracket) + 1 }"

    match_counter = 1
    for m in all_matches:
        m.match_number = match_counter
        match_by_id[m.id] = m
        match_counter += 1
        
        if m.next_match_id:
            if m.next_match_id not in children_by_next_match:
                children_by_next_match[m.next_match_id] = []
            children_by_next_match[m.next_match_id].append(m)
            
        if m.round_number not in rounds_dict:
            rounds_dict[m.round_number] = []
        rounds_dict[m.round_number].append(m)

    for m in all_matches:
        m.prev_match_a = None
        m.prev_match_b = None
        if m.id in children_by_next_match:
            for prev in children_by_next_match[m.id]:
                if prev.position_in_bracket % 2 != 0:
                    m.prev_match_a = prev
                else:
                    m.prev_match_b = prev

    brackets_list = []
    if all_matches:
        all_round_numbers = sorted(rounds_dict.keys())
        max_rounds = 4
        max_initial_matches = 8
        page_index = 1
        
        for round_start_idx in range(0, len(all_round_numbers), max_rounds):
            chunk_rounds = all_round_numbers[round_start_idx : round_start_idx + max_rounds]
            first_round_in_chunk = chunk_rounds[0]
            first_round_matches = rounds_dict[first_round_in_chunk]
            
            for match_start_idx in range(0, len(first_round_matches), max_initial_matches):
                chunk_matches = first_round_matches[match_start_idx : match_start_idx + max_initial_matches]
                
                page_rounds_dict = {}
                page_rounds_dict[first_round_in_chunk] = chunk_matches
                
                current_layer_matches = chunk_matches
                for r in chunk_rounds[1:]:
                    next_layer_set = {m.next_match_id: True for m in current_layer_matches if m.next_match_id}
                    next_layer_matches = [m for m in rounds_dict.get(r, []) if m.id in next_layer_set]
                    if not next_layer_matches:
                        break
                    page_rounds_dict[r] = next_layer_matches
                    current_layer_matches = next_layer_matches
                    
                brackets_list.append({
                    'name': f"{category.name} - Parte {page_index}",
                    'rounds': page_rounds_dict
                })
                page_index += 1
                
        if len(brackets_list) == 1:
            brackets_list[0]['name'] = category.name

    return render(request, 'knockout_bracket_print.html', {
        'club':       club,
        'tournament': tournament,
        'category':   category,
        'brackets':   brackets_list,
    })

# ==========================================
# Inscrições
# ==========================================

from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect

@login_required
def registration_step1(request, club_id, tournament_id):
    from .models import Club, Tournament, Category, CategoryPlayer
    club = get_object_or_404(Club, id=club_id)
    tournament = get_object_or_404(Tournament, id=tournament_id, club=club)
    
    if not tournament.use_site_registration or not tournament.is_in_registration_phase:
        if tournament.tournament_type == 'knockout':
            return redirect('clubs:knockout_detail', club_id=club.id, tournament_id=tournament.id)
        else:
            return redirect('clubs:ranking_detail', club_id=club.id, tournament_id=tournament.id)
    
    categories = tournament.categories.all().order_by('name')
    
    # Prepara as categorias com info de limite de vagas
    for cat in categories:
        cat.current_players_count = cat.players.count()
        cat.is_full = False
        if cat.use_limited_registrations and cat.max_players and cat.current_players_count >= cat.max_players:
            cat.is_full = True

    if request.method == 'POST':
        category_id = request.POST.get('category_id')
        if category_id:
            # Armazena na sessão e vai pro passo 2
            request.session['registration_tournament_id'] = tournament_id
            request.session['registration_category_id'] = category_id
            return redirect('clubs:registration_step2', club_id=club.id, tournament_id=tournament.id)
            
    return render(request, 'registration_step1.html', {
        'club': club,
        'tournament': tournament,
        'categories': categories,
    })

@login_required
def registration_step2(request, club_id, tournament_id):
    from .models import Club, Tournament, Category, TournamentFee
    club = get_object_or_404(Club, id=club_id)
    tournament = get_object_or_404(Tournament, id=tournament_id, club=club)
    
    cat_id = request.session.get('registration_category_id')
    if not cat_id or request.session.get('registration_tournament_id') != tournament_id:
        return redirect('clubs:registration_step1', club_id=club.id, tournament_id=tournament.id)
        
    category = get_object_or_404(Category, id=cat_id, tournament=tournament)
    fees = tournament.fees.all()
    
    if request.method == 'POST':
        fee_id = request.POST.get('fee_id')
        confirm_profile = request.POST.get('confirm_profile') == 'on'
        confirm_terms = request.POST.get('confirm_terms') == 'on'
        
        if fee_id and confirm_profile and confirm_terms:
            request.session['registration_fee_id'] = fee_id
            return redirect('clubs:registration_step3', club_id=club.id, tournament_id=tournament.id)
            
    return render(request, 'registration_step2.html', {
        'club': club,
        'tournament': tournament,
        'category': category,
        'fees': fees,
    })

@login_required
def registration_step3(request, club_id, tournament_id):
    from .models import Club, Tournament, Category, TournamentFee, CategoryPlayer
    club = get_object_or_404(Club, id=club_id)
    tournament = get_object_or_404(Tournament, id=tournament_id, club=club)
    
    cat_id = request.session.get('registration_category_id')
    fee_id = request.session.get('registration_fee_id')
    
    if not cat_id or not fee_id or request.session.get('registration_tournament_id') != tournament_id:
        return redirect('clubs:registration_step1', club_id=club.id, tournament_id=tournament.id)
        
    category = get_object_or_404(Category, id=cat_id, tournament=tournament)
    fee = get_object_or_404(TournamentFee, id=fee_id, tournament=tournament)
    
    # Verifica se o usuario já tem player account
    player_profile = request.user.player_profiles.filter(club=club).first()
    if not player_profile:
        # Cria profile se não tiver
        from .models import Player
        player_profile, created = Player.objects.get_or_create(
            user=request.user, 
            club=club, 
            defaults={'name': request.user.get_full_name() or request.user.username}
        )
        
    active_players_count = category.players.exclude(payment_status__in=['waitlist', 'cancelled']).count()
    is_waitlist_mode = False
    
    existing_cp = CategoryPlayer.objects.filter(category=category, player=player_profile).first()
    
    if category.use_limited_registrations and category.max_players and active_players_count >= category.max_players:
        if not (existing_cp and existing_cp.payment_status == 'pending_waitlist'):
            is_waitlist_mode = True
    
    if request.method == 'POST':
        is_waitlist_mode_post = request.POST.get('is_waitlist_mode') == 'true'
        
        # Finaliza a inscrição
        if not existing_cp:
            status = 'waitlist' if is_waitlist_mode_post else 'pending'
            
            x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
            ip = x_forwarded_for.split(',')[0] if x_forwarded_for else request.META.get('REMOTE_ADDR')
            from django.utils import timezone

            CategoryPlayer.objects.create(
                category=category,
                player=player_profile,
                fee=fee,
                payment_status=status,
                terms_accepted=True,
                terms_version="v1.0_2024",
                consent_ip=ip,
                consent_date=timezone.now()
            )
        elif existing_cp.payment_status == 'pending_waitlist':
            existing_cp.payment_status = 'pending'
            existing_cp.save()
        
        # Limpa sessao
        if 'registration_category_id' in request.session: del request.session['registration_category_id']
        if 'registration_fee_id' in request.session: del request.session['registration_fee_id']
        if 'registration_tournament_id' in request.session: del request.session['registration_tournament_id']
        
        return redirect('clubs:registration_success', club_id=club.id, tournament_id=tournament.id)

    return render(request, 'registration_step3.html', {
        'club': club,
        'tournament': tournament,
        'category': category,
        'fee': fee,
        'player_profile': player_profile,
        'is_waitlist_mode': is_waitlist_mode,
        'is_pending_waitlist': existing_cp and existing_cp.payment_status == 'pending_waitlist',
    })

@login_required
def registration_resume(request, club_id, tournament_id, cp_id):
    from .models import CategoryPlayer, Club, Tournament
    club = get_object_or_404(Club, id=club_id)
    tournament = get_object_or_404(Tournament, id=tournament_id, club=club)
    cp = get_object_or_404(CategoryPlayer, id=cp_id, category__tournament=tournament)
    
    # Check if user owns this profile
    if cp.player.user != request.user:
        return redirect('athlete_dashboard')
        
    request.session['registration_tournament_id'] = tournament.id
    request.session['registration_category_id'] = cp.category.id
    if cp.fee:
        request.session['registration_fee_id'] = cp.fee.id
        
    return redirect('clubs:registration_step3', club_id=club.id, tournament_id=tournament.id)

@login_required
def registration_success(request, club_id, tournament_id):
    from .models import Club, Tournament, CategoryPlayer
    club = get_object_or_404(Club, id=club_id)
    tournament = get_object_or_404(Tournament, id=tournament_id, club=club)
    
    # Pegar a última inscrição desse usuário nesse torneio para ver o status
    latest_cp = CategoryPlayer.objects.filter(
        player__user=request.user, 
        category__tournament=tournament
    ).order_by('-id').first()
    
    return render(request, 'registration_success.html', {
        'club': club,
        'tournament': tournament,
        'latest_cp': latest_cp,
    })

# ==========================================
# Agenda Pública de Quadras
# ==========================================
def public_schedule(request, club_id):
    """Página onde os sócios e funcionários podem ver a ocupação das quadras."""
    from django.db.models.functions import TruncDate
    from django.db.models import Case, When, F, DateField, DateTimeField
    
    club = get_object_or_404(Club, id=club_id)
    
    date_str = request.GET.get('data')
    try:
        filter_date = datetime.datetime.strptime(date_str, '%Y-%m-%d').date() if date_str else timezone.localdate()
    except ValueError:
        filter_date = timezone.localdate()

    # Jogos agendados e aguardando confirmação (oculta jogos cuja programação do torneio não foi publicada)
    matches = Match.objects.filter(
        tournament__club=club,
        tournament__hide_schedule=False,
        schedule_status__in=['agendado', 'aguardando_adversario'],
        status='pending'
    ).annotate(
        effective_date=Case(
            When(schedule_status='agendado', then=TruncDate('scheduled_datetime')),
            When(schedule_status='aguardando_adversario', then=TruncDate('proposed_datetime')),
            output_field=DateField()
        ),
        effective_datetime=Case(
            When(schedule_status='agendado', then=F('scheduled_datetime')),
            When(schedule_status='aguardando_adversario', then=F('proposed_datetime')),
            output_field=DateTimeField()
        )
    ).filter(
        effective_date=filter_date
    ).select_related('court', 'proposed_court', 'player_a', 'player_b', 'tournament').order_by('effective_datetime')
    
    from datetime import timedelta
    today = timezone.localdate()
    
    first_date = today
    last_date = today + timedelta(days=7)
    
    # Calculate prev and next dates within the 7-day window
    prev_date = (filter_date - timedelta(days=1)) if filter_date > today else None
    next_date = (filter_date + timedelta(days=1)) if filter_date < last_date else None
    
    # Determine the text for the current date display
    if filter_date == today:
        date_display = f"Hoje, {filter_date.strftime('%d/%m')}"
    else:
        weekdays = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
        wd = weekdays[filter_date.weekday()]
        date_display = f"{wd}, {filter_date.strftime('%d/%m')}"
    
    return render(request, 'public_schedule.html', {
        'club': club,
        'matches': matches,
        'filter_date': filter_date,
        'first_date': first_date,
        'last_date': last_date,
        'prev_date': prev_date,
        'next_date': next_date,
        'date_display': date_display,
    })

