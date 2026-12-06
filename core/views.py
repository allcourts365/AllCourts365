from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import HttpResponse, JsonResponse
from django.conf import settings
import os
from .forms import UserForm, UserProfileForm, PlayerLinkRequestForm
from .models import PlayerLinkRequest, UserProfile
import json
from clubs.models import Club, Player, Match, Court
from django.db.models import Q
from datetime import datetime, timedelta
from django.utils import timezone

def home(request):
    return render(request, 'home.html')

from django.contrib.auth import logout
from django.shortcuts import redirect

def logout_and_redirect(request):
    next_url = request.GET.get('next', '/')
    logout(request)
    return redirect(next_url)

def terms_of_use(request):
    return render(request, 'terms_of_use.html')

def privacy_policy(request):
    return render(request, 'privacy_policy.html')

@login_required
def require_terms_acceptance(request):
    if request.method == 'POST':
        terms_agreement = request.POST.get('terms_agreement') == 'on'
        if terms_agreement:
            # Obter IP
            x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
            ip = x_forwarded_for.split(',')[0] if x_forwarded_for else request.META.get('REMOTE_ADDR')
            
            from django.utils import timezone
            profile = request.user.profile
            profile.terms_accepted = True
            profile.terms_version = "v1.0_2024"
            profile.consent_ip = ip
            profile.consent_date = timezone.now()
            profile.save()
            
            messages.success(request, 'Termos aceitos com sucesso! Obrigado.')
            next_url = request.GET.get('next', 'login_redirect')
            return redirect(next_url)
        else:
            messages.error(request, 'Você precisa aceitar os termos para continuar.')
            
    return render(request, 'require_terms_acceptance.html')


@login_required
def delete_account(request):
    if request.method == 'POST':
        user = request.user
        logout(request)
        user.delete()
        messages.success(request, 'Sua conta e todos os dados vinculados foram apagados com sucesso.')
        return redirect('home')
    return redirect('athlete_dashboard')

@login_required
def login_redirect(request):
    user = request.user
    
    # 1. Se for membro da equipe ou superuser, vai para o painel admin do django
    if user.is_staff or user.is_superuser:
        return redirect('/admin/')
    
    # 2. Se for administrador de algum clube, vai pro Admin do clube
    if user.managed_clubs.exists():
        return render(request, 'admin_redirect.html')
        
    # 2.5 Se o usuário tiver inscrição 'pending_waitlist', forçar ida pro pagamento (Step 3)
    from clubs.models import CategoryPlayer
    pending_cp = CategoryPlayer.objects.filter(player__user=user, payment_status='pending_waitlist').first()
    if pending_cp:
        return redirect('clubs:registration_resume', club_id=pending_cp.category.tournament.club.id, tournament_id=pending_cp.category.tournament.id, cp_id=pending_cp.id)
        
    # 3. Atletas e usuários novos vão para a seleção de clube
    # (a view my_clubs redireciona automaticamente se só houver 1 clube)
    return redirect('clubs:my_clubs')

@login_required
def athlete_dashboard(request):
    user = request.user
    profile = user.profile
    
    # 1. Determinar o Clube Ativo e o Perfil de Atleta (Player) correspondente
    club_id_str = request.GET.get('club') or request.POST.get('active_club_id') or request.session.get('active_club_id')
    
    if not club_id_str:
        first_profile = user.player_profiles.first()
        if first_profile:
            club_id_str = str(first_profile.club_id)
        else:
            club_id_str = 'all'
        
    club_id = None
    if club_id_str and club_id_str != 'all':
        try:
            club_id = int(club_id_str)
        except ValueError:
            pass
            
    my_profiles = user.player_profiles.all()
    active_profile = None
    linked_club = None
    
    if club_id:
        active_profile = my_profiles.filter(club_id=club_id).first()
        if not active_profile:
            try:
                linked_club = Club.objects.get(id=club_id)
            except Club.DoesNotExist:
                pass
                
    # Para a aba Meu Perfil, definimos um default player_profile se houver, 
    # mesmo que a visão seja global, para poder atualizar dados do usuário.
    default_profile = my_profiles.first()
    
    print(f'DEBUG: club_id_str={club_id_str}, club_id={club_id}, active_profile={active_profile}, linked_club={linked_club}')
    if club_id_str == 'all':
        request.session['active_club_id'] = 'all'
        request.session['current_club_id'] = 'all'
        # linked_club e active_profile permanecem None na visão global
    elif active_profile:
        linked_club = active_profile.club
        request.session['active_club_id'] = str(linked_club.id)
        request.session['current_club_id'] = str(linked_club.id)
    elif linked_club:
        request.session['active_club_id'] = str(linked_club.id)
        request.session['current_club_id'] = str(linked_club.id)
        
    user_form = UserForm(instance=user)
    profile_form = UserProfileForm(instance=profile)
    link_form = PlayerLinkRequestForm()
    
    if request.method == 'POST':
        if 'update_profile' in request.POST:
            user_form = UserForm(request.POST, instance=user)
            profile_form = UserProfileForm(request.POST, instance=profile)
            if user_form.is_valid() and profile_form.is_valid():
                user_form.save()
                profile_form.save()
                from clubs.models import Department
                for prof in my_profiles:
                    if f'has_sports_field_{prof.id}' in request.POST:
                        raw_ids = [int(x) for x in request.POST.getlist(f'player_departments_{prof.id}') if x.isdigit()]
                        valid_depts = Department.objects.filter(club=prof.club, is_active=True, id__in=raw_ids)
                        prof.departments.set(valid_depts)
                messages.success(request, 'Perfil atualizado com sucesso!')
                return redirect('athlete_dashboard')
            else:
                print("UserForm Errors:", user_form.errors)
                print("ProfileForm Errors:", profile_form.errors)
                
        elif 'save_athlete_name' in request.POST:
            import re as _re
            claimed_player_id = (request.POST.get('claimed_player_id') or '').strip()
            raw_name = _re.sub(r'\s+', ' ', (request.POST.get('athlete_name') or '').strip()).upper()

            if claimed_player_id.isdigit():
                claimed_player = Player.objects.filter(
                    id=int(claimed_player_id),
                    user__isnull=True,
                ).select_related('club').first()
                if not claimed_player:
                    messages.error(request, 'Este perfil de atleta não está mais disponível para vínculo.')
                    return redirect('athlete_dashboard')
                profile.athlete_name = claimed_player.name.strip().upper()[:100]
                profile.save(update_fields=['athlete_name'])
                request.session['preselect_link_club_id'] = claimed_player.club_id
                request.session['preselect_link_player_id'] = claimed_player.id
                messages.success(
                    request,
                    f'Nome de atleta definido como {profile.athlete_name}! Agora confirme e envie sua solicitação de vínculo para {claimed_player.club.name}.',
                )
                return redirect('athlete_dashboard')

            if len(raw_name) < 3 or len(raw_name) > 25:
                messages.error(request, 'O Nome de Atleta deve ter entre 3 e 25 caracteres.')
                return redirect('athlete_dashboard')
            if 'BYE' in raw_name.split():
                messages.error(request, 'Escolha um Nome de Atleta válido.')
                return redirect('athlete_dashboard')

            taken_by_user = (
                UserProfile.objects.filter(athlete_name__iexact=raw_name).exclude(user=user).exists()
                or Player.objects.filter(name__iexact=raw_name, user__isnull=False).exclude(user=user).exists()
            )
            if taken_by_user:
                messages.error(request, f'O nome "{raw_name}" já está em uso por outro atleta. Escolha outro nome.')
                return redirect('athlete_dashboard')

            exact_unlinked = Player.objects.filter(
                name__iexact=raw_name,
                user__isnull=True,
                club__is_visible=True,
            ).exclude(name__icontains='Bye').exists()
            if exact_unlinked:
                messages.error(
                    request,
                    f'Já existe um atleta cadastrado como "{raw_name}" sem conta vinculada. Se for você, clique em "Sim, sou eu"; caso contrário, escolha outro nome.',
                )
                return redirect('athlete_dashboard')

            profile.athlete_name = raw_name
            profile.save(update_fields=['athlete_name'])
            request.session.pop('preselect_link_club_id', None)
            request.session.pop('preselect_link_player_id', None)
            messages.success(request, f'Nome de atleta "{raw_name}" salvo! Agora escolha o clube e envie sua solicitação de vínculo.')
            return redirect('athlete_dashboard')

        elif 'link_request' in request.POST:
            club_post_id = (request.POST.get('club') or '').strip()
            claimed_player_post_id = (request.POST.get('claimed_player_id') or '').strip()
            target_club = Club.objects.filter(id=club_post_id, is_visible=True).first() if club_post_id.isdigit() else None
            effective_athlete_name = (profile.athlete_name or (my_profiles.first().name if my_profiles.exists() else '')).strip().upper()

            if not target_club:
                messages.error(request, 'Selecione um clube válido para solicitar vínculo.')
                return redirect('athlete_dashboard')
            if not effective_athlete_name:
                messages.warning(request, 'Defina primeiro o seu Nome de Atleta antes de solicitar vínculo.')
                return redirect('athlete_dashboard')

            if PlayerLinkRequest.objects.filter(user=user, club=target_club, status='pending').exists():
                messages.warning(request, 'Você já tem uma solicitação de vínculo em análise para este clube!')
                return redirect('athlete_dashboard')
            if Player.objects.filter(user=user, club=target_club).exists():
                messages.warning(request, 'Você já possui um vínculo com este clube!')
                return redirect('athlete_dashboard')

            target_player = None
            if claimed_player_post_id.isdigit():
                target_player = Player.objects.filter(
                    id=int(claimed_player_post_id),
                    club=target_club,
                    user__isnull=True,
                ).first()
            if not target_player:
                target_player = Player.objects.filter(
                    club=target_club,
                    name__iexact=effective_athlete_name,
                    user__isnull=True,
                ).first()

            PlayerLinkRequest.objects.create(
                user=user,
                club=target_club,
                player=target_player,
                requested_player_name=target_player.name if target_player else effective_athlete_name,
            )
            request.session.pop('preselect_link_club_id', None)
            request.session.pop('preselect_link_player_id', None)
            messages.success(request, 'Solicitação enviada! Aguarde a aprovação do clube.')
            return redirect('athlete_dashboard')
        elif 'resubmit_link_request' in request.POST:
            req_id = request.POST.get('request_id')
            try:
                req = PlayerLinkRequest.objects.get(id=req_id, user=user)
                if req.status == 'rejected':
                    req.status = 'pending'
                    req.save()
                    messages.success(request, 'Solicitação enviada novamente! Aguarde a aprovação do clube.')
            except PlayerLinkRequest.DoesNotExist:
                messages.error(request, 'Solicitação não encontrada.')
            return redirect('athlete_dashboard')
                
        elif 'schedule_match' in request.POST:
            match_id = request.POST.get('match_id')
            court_id = request.POST.get('court')
            date_str = request.POST.get('date')
            time_str = request.POST.get('time')
            
            try:
                match = Match.objects.get(id=match_id)
                active_profile = match.player_a if match.player_a and match.player_a.user_id == user.id else (match.player_b if match.player_b and match.player_b.user_id == user.id else active_profile)
                
                # Marcar mensagens relacionadas como lidas
                from core.models import Message
                Message.objects.filter(related_match=match, recipient=user, is_read=False).update(is_read=True)
                
                court = Court.objects.select_related('club', 'department').get(id=court_id)
                eff_club = match.effective_club
                eff_dept = match.effective_department
                if eff_club and not Court.for_context(eff_club, department=eff_dept).filter(id=court.id).exists():
                    messages.error(request, 'Este local de jogo pertence a outro esporte e não pode ser usado nesta partida.')
                    return redirect('athlete_dashboard')
                
                # Checa se o usuário é realmente um dos jogadores
                if active_profile not in [match.player_a, match.player_b]:
                    messages.error(request, 'Você não tem permissão para agendar este jogo.')
                    return redirect('athlete_dashboard')
                    
                # Checa se é a rodada atual
                if match.round_number != match.tournament.current_round:
                    messages.error(request, 'Só é possível agendar jogos da rodada atual.')
                    return redirect('athlete_dashboard')
                    
                dt_str = f"{date_str} {time_str}"
                scheduled_dt = datetime.strptime(dt_str, "%Y-%m-%d %H:%M")
                scheduled_dt = timezone.make_aware(scheduled_dt)
                
                is_past_adjustment = False
                if match.schedule_status == 'agendado' and match.status == 'pending':
                    if scheduled_dt < timezone.now():
                        is_past_adjustment = True

                # Validação de Horário no Passado
                if scheduled_dt < timezone.now() and not is_past_adjustment:
                    messages.error(request, 'Não é possível agendar um jogo em um horário no passado.')
                    return redirect('athlete_dashboard')
                
                # Validação de Horário de Expediente
                weekday = scheduled_dt.weekday() # 0 = Monday, 6 = Sunday
                club_obj = match.tournament.club
                t = scheduled_dt.time()
                
                valid_time = False
                if weekday < 5: # Segunda a Sexta
                    if club_obj.weekday_open and club_obj.weekday_close and club_obj.weekday_open <= t <= club_obj.weekday_close:
                        valid_time = True
                elif weekday == 5: # Sábado
                    if club_obj.saturday_open and club_obj.saturday_close and club_obj.saturday_open <= t <= club_obj.saturday_close:
                        valid_time = True
                else: # Domingo
                    if club_obj.sunday_open and club_obj.sunday_close and club_obj.sunday_open <= t <= club_obj.sunday_close:
                        valid_time = True
                        
                if not valid_time:
                    messages.error(request, 'O horário escolhido está fora do expediente do clube para este dia.')
                    return redirect('athlete_dashboard')
                
                # Validação de Conflito de Horário (1h30m = 90 min) na MESMA quadra
                conflict_start = scheduled_dt - timedelta(minutes=89)
                conflict_end = scheduled_dt + timedelta(minutes=89)
                
                conflicts = Match.objects.filter(
                    court=court,
                    scheduled_datetime__range=(conflict_start, conflict_end)
                ).exclude(id=match.id)
                
                if conflicts.exists():
                    messages.error(request, 'A quadra selecionada já possui um jogo marcado próximo a este horário (conflito de 1h30m).')
                elif is_past_adjustment:
                    match.scheduled_datetime = scheduled_dt
                    match.court = court
                    match.save()
                    
                    # Notify opponent about the adjustment
                    opponent = match.player_b if match.player_a and match.player_a.user_id == user.id else match.player_a
                    if opponent and opponent.user:
                        from core.models import Message
                        Message.objects.create(
                            sender=user,
                            recipient=opponent.user,
                            subject="Ajuste de Horário",
                            body=f"{active_profile.name} ajustou o horário do jogo {match.tournament.name if match.tournament else 'Amistoso'} para a data/hora real em que ocorreu: {scheduled_dt.strftime('%d/%m/%Y às %H:%M')}.",
                            related_match=match
                        )
                        
                    messages.success(request, 'Horário do jogo ajustado com sucesso.')
                else:
                    # Se já havia um agendamento/proposta anterior, registra que é um reagendamento
                    is_reschedule = match.schedule_status in ['agendado', 'aguardando_adversario']
                    old_datetime = match.scheduled_datetime
                    
                    # Deleta mensagens antigas de agendamento/reagendamento pendentes
                    from core.models import Message
                    Message.objects.filter(related_match=match, subject__in=["Proposta de Agendamento", "Reagendamento Proposto"]).delete()
                    
                    # Limpa o agendamento anterior
                    match.scheduled_datetime = None
                    match.court = None
                    
                    # Salva nova proposta
                    match.proposed_court = court
                    match.proposed_datetime = scheduled_dt
                    match.schedule_status = 'aguardando_adversario'
                    match.proposed_by = active_profile
                    match.save()
                    
                    # Notify opponent
                    opponent = match.player_b if match.player_a and match.player_a.user_id == user.id else match.player_a
                    if opponent and opponent.user:
                        from core.models import Message
                        if is_reschedule:
                            subject = "Reagendamento Proposto"
                            body = f"{active_profile.name} está propondo um REAGENDAMENTO do jogo {match.tournament.name} do {match.tournament.club.name} (Rodada {match.round_number}). Nova proposta: {scheduled_dt.strftime('%d/%m/%Y às %H:%M')} na {court.name}. O agendamento anterior foi cancelado. Vá para o novo agendamento clicando no botão abaixo."
                        else:
                            subject = "Proposta de Agendamento"
                            body = f"{active_profile.name} propôs agendar o jogo {match.tournament.name} do {match.tournament.club.name} (Rodada {match.round_number}) para o dia {scheduled_dt.strftime('%d/%m/%Y às %H:%M')} na {court.name}. Vá para o novo agendamento clicando no botão abaixo."
                        Message.objects.create(
                            sender=user,
                            recipient=opponent.user,
                            subject=subject,
                            body=body,
                            related_match=match
                        )
                    
                    if is_reschedule:
                        messages.success(request, 'Reagendamento proposto! O adversário foi notificado para confirmar.')
                    else:
                        messages.success(request, 'Proposta de agendamento enviada com sucesso ao seu adversário!')
                    
            except Exception as e:
                messages.error(request, f'Erro ao agendar o jogo: {str(e)}')
            return redirect(reverse('athlete_dashboard') + '?tab=mensagens')
            
        elif 'accept_schedule' in request.POST:
            match_id = request.POST.get('match_id')
            try:
                match = Match.objects.get(id=match_id)
                active_profile = match.player_a if match.player_a and match.player_a.user_id == user.id else (match.player_b if match.player_b and match.player_b.user_id == user.id else active_profile)
                
                # Marcar mensagens relacionadas como lidas
                from core.models import Message
                Message.objects.filter(related_match=match, recipient=user, is_read=False).update(is_read=True)
                
                # Verifica se a pessoa logada é realmente do jogo
                if active_profile not in [match.player_a, match.player_b]:
                    messages.error(request, 'Permissão negada.')
                    return redirect('athlete_dashboard')
                    
                if match.schedule_status != 'aguardando_adversario':
                    messages.error(request, 'Não há proposta pendente para este jogo.')
                    return redirect('athlete_dashboard')
                    
                # Checa conflitos de novo antes de cravar
                conflict_start = match.proposed_datetime - timedelta(minutes=89)
                conflict_end = match.proposed_datetime + timedelta(minutes=89)
                
                conflicts = Match.objects.filter(
                    court=match.proposed_court,
                    scheduled_datetime__range=(conflict_start, conflict_end)
                ).exclude(id=match.id)
                
                if conflicts.exists():
                    messages.error(request, 'A quadra não está mais disponível neste horário. Por favor, recuse e proponha um novo horário.')
                else:
                    match.scheduled_datetime = match.proposed_datetime
                    match.court = match.proposed_court
                    match.schedule_status = 'agendado'
                    match.save()
                    
                    if match.proposed_by and match.proposed_by.user:
                        from core.models import Message
                        local_dt = timezone.localtime(match.scheduled_datetime)
                        Message.objects.create(
                            sender=user,
                            recipient=match.proposed_by.user,
                            subject="Agendamento Aceito!",
                            body=f"{active_profile.name} aceitou sua proposta! O jogo {match.tournament.name} do {match.tournament.club.name} foi marcado para {local_dt.strftime('%d/%m/%Y às %H:%M')} na {match.court.name}.",
                            related_match=match
                        )
                    messages.success(request, 'Agendamento confirmado com sucesso!')
            except Exception as e:
                messages.error(request, f'Erro: {str(e)}')
            return redirect(reverse('athlete_dashboard') + '?tab=mensagens')
                
        elif 'decline_schedule' in request.POST:
            match_id = request.POST.get('match_id')
            try:
                match = Match.objects.get(id=match_id)
                active_profile = match.player_a if match.player_a and match.player_a.user_id == user.id else (match.player_b if match.player_b and match.player_b.user_id == user.id else active_profile)
                # Marcar mensagens relacionadas como lidas
                from core.models import Message
                Message.objects.filter(related_match=match, recipient=user, is_read=False).update(is_read=True)
                
                if active_profile not in [match.player_a, match.player_b]:
                    messages.error(request, 'Permissão negada.')
                    return redirect('athlete_dashboard')
                    
                proposer = match.proposed_by
                
                match.schedule_status = 'unagendado'
                match.proposed_datetime = None
                match.proposed_court = None
                match.proposed_by = None
                match.save()
                
                if proposer and proposer.user:
                    from core.models import Message
                    Message.objects.create(
                        sender=user,
                        recipient=proposer.user,
                        subject="Proposta Recusada - Aguardando Contraproposta",
                        body=f"{active_profile.name} recusou sua proposta de agendamento do jogo {match.tournament.name} do {match.tournament.club.name} e vai sugerir um novo horário.",
                        related_match=match
                    )
                messages.success(request, 'Proposta recusada. A agenda está aberta para você sugerir um novo horário!')
            except Exception as e:
                messages.error(request, f'Erro: {str(e)}')
                return redirect('athlete_dashboard')
            # Redireciona para o novo calendário para fazer a contraproposta
            return redirect('athlete_calendar')
                
        elif 'delete_schedule' in request.POST:
            match_id = request.POST.get('match_id')
            try:
                match = Match.objects.get(id=match_id)
                active_profile = match.player_a if match.player_a and match.player_a.user_id == user.id else (match.player_b if match.player_b and match.player_b.user_id == user.id else active_profile)
                
                # Marcar mensagens relacionadas como lidas
                from core.models import Message
                Message.objects.filter(related_match=match, recipient=user, is_read=False).update(is_read=True)
                
                if active_profile not in [match.player_a, match.player_b]:
                    messages.error(request, 'Permissão negada.')
                    return redirect('athlete_dashboard')
                
                # Avisar o outro jogador que o agendamento foi apagado
                opponent = match.player_b if match.player_a and match.player_a.user_id == user.id else match.player_a
                if opponent and opponent.user and (match.schedule_status == 'agendado' or match.schedule_status == 'aguardando_adversario'):
                    from core.models import Message
                    Message.objects.create(
                        sender=user,
                        recipient=opponent.user,
                        subject="Agendamento Cancelado",
                        body=f"{active_profile.name} excluiu o agendamento atual do jogo {match.tournament.name} do {match.tournament.club.name}. Vocês precisam combinar e marcar um novo horário.",
                        related_match=match
                    )
                    
                match.schedule_status = 'unagendado'
                match.scheduled_datetime = None
                match.court = None
                match.proposed_datetime = None
                match.proposed_court = None
                match.proposed_by = None
                match.save()
                
                messages.success(request, 'Agendamento excluído com sucesso. Você já pode remarcar o jogo.')
            except Exception as e:
                messages.error(request, f'Erro: {str(e)}')
            return redirect(reverse('athlete_dashboard') + '?tab=mensagens')

        # --- Lógica de Lançamento de Resultados e Mensagens ---
        elif 'submit_result' in request.POST:
            match_id = request.POST.get('match_id')
            try:
                match = Match.objects.get(id=match_id)
                active_profile = match.player_a if match.player_a and match.player_a.user_id == user.id else (match.player_b if match.player_b and match.player_b.user_id == user.id else active_profile)
                
                # Marcar mensagens relacionadas como lidas
                from core.models import Message
                Message.objects.filter(related_match=match, recipient=user, is_read=False).update(is_read=True)
                
                # Verifica se o usuário é um dos jogadores e se o jogo está pendente
                if active_profile not in [match.player_a, match.player_b] or match.status != 'pending':
                    messages.error(request, 'Não é possível lançar resultado para este jogo.')
                    return redirect('athlete_dashboard')
                
                # Monta o JSON com as parciais propostas
                proposed = {
                    'sets_a': request.POST.get('sets_a'), 'sets_b': request.POST.get('sets_b'),
                    'set1_a': request.POST.get('set1_a'), 'set1_b': request.POST.get('set1_b'),
                    'set2_a': request.POST.get('set2_a'), 'set2_b': request.POST.get('set2_b'),
                    'set3_a': request.POST.get('set3_a'), 'set3_b': request.POST.get('set3_b'),
                    'set4_a': request.POST.get('set4_a'), 'set4_b': request.POST.get('set4_b'),
                    'set5_a': request.POST.get('set5_a'), 'set5_b': request.POST.get('set5_b'),
                }
                
                # Limpa valores vazios e converte pra int
                for k, v in proposed.items():
                    proposed[k] = int(v) if v else None
                    
                # Validação de placar incompleto
                sets_a = proposed.get('sets_a') or 0
                sets_b = proposed.get('sets_b') or 0
                
                has_games = any(proposed.get(f'set{i}_{p}') is not None for i in range(1,6) for p in ['a','b'])
                if has_games:
                    sa = 0
                    sb = 0
                    for i in range(1, 6):
                        ga = proposed.get(f'set{i}_a')
                        gb = proposed.get(f'set{i}_b')
                        if ga is not None and gb is not None:
                            if ga > gb: sa += 1
                            elif gb > ga: sb += 1
                    sets_a = sa
                    sets_b = sb

                sets_to_win = match.tournament.sets_to_win if match.tournament else 2
                
                if sets_a < sets_to_win and sets_b < sets_to_win:
                    messages.error(request, f'Placar inválido: o vencedor precisa de pelo menos {sets_to_win} sets para encerrar a partida (ex: W.O. deve ser lançado como {sets_to_win} a 0).')
                    return redirect('athlete_dashboard')
                    
                is_future_adjustment = request.POST.get('is_future_adjustment') == 'true'
                if is_future_adjustment:
                    adj_date = request.POST.get('adjustment_date')
                    adj_time = request.POST.get('adjustment_time')
                    adj_court = request.POST.get('adjustment_court')
                    if adj_date and adj_time:
                        dt_str = f"{adj_date} {adj_time}"
                        scheduled_dt = datetime.strptime(dt_str, "%Y-%m-%d %H:%M")
                        match.scheduled_datetime = timezone.make_aware(scheduled_dt)
                    if adj_court:
                        match.court_id = adj_court
                    
                match.proposed_result_json = proposed
                match.result_status = 'pending_approval'
                match.reported_by = active_profile
                match.save()
                
                # Envia mensagem para o adversário
                opponent = match.player_b if match.player_a and match.player_a.user_id == user.id else match.player_a
                if opponent and opponent.user:
                    from core.models import Message
                    Message.objects.create(
                        sender=user,
                        recipient=opponent.user,
                        subject="Novo Resultado Lançado",
                        body=f"{active_profile.name} propôs o resultado do jogo {match.tournament.name} do {match.tournament.club.name} (Rodada {match.round_number}). Por favor, avalie esta proposta abaixo (Aceitar ou Recusar e Propor Novo).",
                        related_match=match
                    )
                
                messages.success(request, 'Resultado lançado! Aguardando aprovação do adversário.')
            except Exception as e:
                messages.error(request, f'Erro ao lançar resultado: {str(e)}')
            return redirect(reverse('athlete_dashboard') + '?tab=mensagens')
            
        elif 'accept_result' in request.POST:
            match_id = request.POST.get('match_id')
            try:
                match = Match.objects.get(id=match_id)
                active_profile = match.player_a if match.player_a and match.player_a.user_id == user.id else (match.player_b if match.player_b and match.player_b.user_id == user.id else active_profile)
                # Marcar mensagens relacionadas como lidas
                from core.models import Message
                Message.objects.filter(related_match=match, recipient=user, is_read=False).update(is_read=True)
                
                if active_profile not in [match.player_a, match.player_b] or match.result_status != 'pending_approval' or match.reported_by == active_profile:
                    messages.error(request, 'Você não pode aceitar este resultado.')
                    return redirect('athlete_dashboard')
                
                proposed = match.proposed_result_json or {}
                
                # Transfere os valores do JSON para os campos reais do modelo
                match.sets_a = proposed.get('sets_a')
                match.sets_b = proposed.get('sets_b')
                match.set1_a = proposed.get('set1_a')
                match.set1_b = proposed.get('set1_b')
                match.set2_a = proposed.get('set2_a')
                match.set2_b = proposed.get('set2_b')
                match.set3_a = proposed.get('set3_a')
                match.set3_b = proposed.get('set3_b')
                match.set4_a = proposed.get('set4_a')
                match.set4_b = proposed.get('set4_b')
                match.set5_a = proposed.get('set5_a')
                match.set5_b = proposed.get('set5_b')
                
                match.result_status = 'approved'
                match.save() # Isso vai acionar o cálculo automático de sets e status no models.py
                
                # Mensagem de confirmação pro lançador original
                if match.reported_by and match.reported_by.user:
                    from core.models import Message
                    Message.objects.create(
                        sender=user,
                        recipient=match.reported_by.user,
                        subject="Resultado Aceito",
                        body=f"{active_profile.name} aceitou o resultado do jogo {match.tournament.name} (Rodada {match.round_number}). O jogo foi finalizado e os pontos computados.",
                        related_match=match
                    )
                    
                messages.success(request, 'Resultado aceito e jogo finalizado!')
            except Exception as e:
                messages.error(request, f'Erro ao aceitar resultado: {str(e)}')
            return redirect(reverse('athlete_dashboard') + '?tab=mensagens')
            
        elif 'mark_message_read' in request.POST:
            msg_id = request.POST.get('message_id')
            try:
                from core.models import Message
                msg = Message.objects.get(id=msg_id, recipient=user)
                msg.is_read = True
                msg.save()
            except:
                pass
            return redirect(reverse('athlete_dashboard') + '?tab=mensagens')
            
        elif 'delete_message' in request.POST:
            msg_id = request.POST.get('message_id')
            try:
                from core.models import Message
                msg = Message.objects.get(id=msg_id, recipient=user)
                msg.delete()
                messages.success(request, 'Mensagem apagada com sucesso.')
            except:
                pass
            return redirect(reverse('athlete_dashboard') + '?tab=mensagens')
    


    # Busca requisições pendentes do usuário focando no clube atual, se houver
    if linked_club:
        pending_request = PlayerLinkRequest.objects.filter(user=user, club=linked_club, status='pending').first()
    else:
        pending_request = PlayerLinkRequest.objects.filter(user=user, status='pending').first()
        
    all_link_requests = PlayerLinkRequest.objects.filter(user=user, status__in=['pending', 'rejected']).select_related('club', 'player')

    # Prepara clubes visíveis e dados de onboarding do Nome de Atleta (sem expor lista de terceiros)
    clubs = Club.objects.filter(is_visible=True).order_by('name')
    user_athlete_name = (profile.athlete_name or '').strip().upper()
    if not user_athlete_name and my_profiles.exists():
        user_athlete_name = my_profiles.first().name.strip().upper()
        profile.athlete_name = user_athlete_name[:100]
        profile.save(update_fields=['athlete_name'])

    needs_athlete_name = (not user_athlete_name) and (not my_profiles.exists())
    preselect_link_club_id = request.session.get('preselect_link_club_id')
    preselect_link_player_id = request.session.get('preselect_link_player_id')
    preselect_link_player = None
    if preselect_link_player_id:
        preselect_link_player = Player.objects.filter(
            id=preselect_link_player_id,
            user__isnull=True,
        ).select_related('club').first()
        if not preselect_link_player:
            request.session.pop('preselect_link_player_id', None)
            preselect_link_player_id = None

    # Prepara os Jogos do Atleta
    my_matches = []
    my_rankings = []
    my_knockouts = []
    my_tournaments = []
    courts = []
    print(f'DEBUG: club_id_str={club_id_str}, club_id={club_id}, active_profile={active_profile}, linked_club={linked_club}')
    
    if club_id_str == 'all' and my_profiles.exists():
        my_matches = Match.objects.filter(
            Q(player_a__in=my_profiles) | Q(player_a2__in=my_profiles) |
            Q(player_b__in=my_profiles) | Q(player_b2__in=my_profiles)
        ).exclude(tournament__hide_brackets=True).select_related('tournament', 'player_a', 'player_a2', 'player_b', 'player_b2', 'court').order_by('-tournament__current_round', 'round_number')
        
        seen_t = set()
        for m in my_matches:
            if m.tournament and m.tournament.id not in seen_t:
                seen_t.add(m.tournament.id)
                my_tournaments.append(m.tournament)
                if m.tournament.tournament_type == 'ranking':
                    my_rankings.append(m.tournament)
                elif m.tournament.tournament_type == 'knockout':
                    my_knockouts.append(m.tournament)
        
        # When in global view, courts can be from all clubs the user is in.
        # This allows the schedule modal to pick any court.
        # However, the api_court_agenda relies on court.club
        clubs_of_user = my_profiles.values_list('club_id', flat=True)
        courts = Court.objects.filter(club__in=clubs_of_user, is_ranking_court=True).select_related('department')
        
    elif active_profile:
        p = active_profile
        my_matches = Match.objects.filter(
            Q(player_a=p) | Q(player_a2=p) | Q(player_b=p) | Q(player_b2=p)
        ).exclude(tournament__hide_brackets=True).select_related('tournament', 'player_a', 'player_a2', 'player_b', 'player_b2', 'court').order_by('-tournament__current_round', 'round_number')
        
        seen_t = set()
        for m in my_matches:
            if m.tournament and m.tournament.id not in seen_t:
                seen_t.add(m.tournament.id)
                my_tournaments.append(m.tournament)
                if m.tournament.tournament_type == 'ranking':
                    my_rankings.append(m.tournament)
                elif m.tournament.tournament_type == 'knockout':
                    my_knockouts.append(m.tournament)
                
        courts = Court.objects.filter(club=linked_club, is_ranking_court=True).select_related('department')

    # Busca Mensagens
    from core.models import Message
    from django.core.paginator import Paginator
    
    user_messages = Message.objects.filter(recipient=user).order_by('-created_at')
    
    msg_date = request.GET.get('msg_date')
    if msg_date:
        try:
            filter_date = datetime.strptime(msg_date, '%Y-%m-%d').date()
            user_messages = user_messages.filter(created_at__date=filter_date)
        except ValueError:
            pass
            
    msg_club_id = request.GET.get('msg_club_id')
    if msg_club_id == 'all' or not msg_club_id:
        pass
    elif msg_club_id:
        try:
            # We filter messages either by their related match club, or if they are broadcast messages (no related match) we just include them for now.
            # But since Broadcast messages don't have a related_match, we can use Q objects to include them if they match or if they have no related_match.
            # For simplicity, if a club is selected, we show messages for that club's matches + broadcast messages without related_match.
            user_messages = user_messages.filter(
                Q(related_match__tournament__club_id=msg_club_id) | Q(related_match__isnull=True)
            )
        except ValueError:
            pass
            
    unread_messages_count = Message.objects.filter(recipient=user, is_read=False).count()
    
    paginator = Paginator(user_messages, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    import os
    from django.conf import settings
    avatars_path = os.path.join(settings.BASE_DIR, 'static', 'Avatares')
    try:
        available_avatars = [f for f in os.listdir(avatars_path) if f.lower().endswith(('.png', '.jpg', '.jpeg'))]
        available_avatars.sort()
    except FileNotFoundError:
        available_avatars = []

    my_club_sports = []
    for prof in my_profiles.select_related('club').prefetch_related('departments'):
        club_depts = list(prof.club.departments.filter(is_active=True).order_by('name'))
        if club_depts:
            sel_ids = set(prof.departments.values_list('id', flat=True))
            if prof.department_id:
                sel_ids.add(prof.department_id)
            my_club_sports.append({
                'player': prof,
                'club': prof.club,
                'departments': club_depts,
                'selected_ids': sel_ids,
            })

    context = {
        'linked_club': linked_club,
        'user_form': user_form,
        'profile_form': profile_form,
        'link_form': link_form,
        'pending_request': pending_request,
        'all_link_requests': all_link_requests,
        'clubs': clubs,
        'needs_athlete_name': needs_athlete_name,
        'user_athlete_name': user_athlete_name,
        'preselect_link_club_id': preselect_link_club_id,
        'preselect_link_player': preselect_link_player,
        'my_matches': my_matches,
        'my_tournaments': my_tournaments,
        'my_rankings': my_rankings,
        'my_knockouts': my_knockouts,
        'courts': courts,
        'user_messages': page_obj,
        'athlete_messages': page_obj,
        'unread_messages_count': unread_messages_count,
        'my_player_profile': active_profile or default_profile,
        'my_profiles': my_profiles,
        'my_club_sports': my_club_sports,
        'available_avatars': available_avatars,
    }
    
    return render(request, 'athlete_dashboard.html', context)

from django.http import JsonResponse


@login_required
def api_check_athlete_name(request):
    import re as _re
    from clubs.models import Player, CategoryPlayer, Match

    raw = _re.sub(r'\s+', ' ', (request.GET.get('name') or '').strip()).upper()
    if len(raw) < 3:
        return JsonResponse({
            'status': 'invalid',
            'normalized': raw,
            'message': 'Digite pelo menos 3 caracteres.',
        })
    if len(raw) > 25:
        return JsonResponse({
            'status': 'invalid',
            'normalized': raw[:25],
            'message': 'Use no máximo 25 caracteres.',
        })
    if 'BYE' in raw.split():
        return JsonResponse({
            'status': 'invalid',
            'normalized': raw,
            'message': 'Escolha um nome de atleta válido.',
        })

    # 1) Verifica se já pertence a outra conta vinculada
    taken_by_user = (
        UserProfile.objects.filter(athlete_name__iexact=raw).exclude(user=request.user).exists()
        or Player.objects.filter(name__iexact=raw, user__isnull=False).exclude(user=request.user).exists()
    )
    if taken_by_user:
        return JsonResponse({
            'status': 'taken',
            'normalized': raw,
            'message': f'O nome "{raw}" já está em uso por outro atleta. Escolha outro nome.',
        })

    # 2) Verifica se existe(m) atleta(s) antigo(s) sem conta vinculada (user=None)
    unlinked_qs = (
        Player.objects.filter(user__isnull=True, club__is_visible=True)
        .exclude(name__icontains='Bye')
        .filter(Q(name__iexact=raw) | Q(name__istartswith=raw + ' '))
        .select_related('club')
        .order_by('name')[:5]
    )
    unlinked_list = list(unlinked_qs)
    if unlinked_list:
        matches_payload = []
        has_exact = False
        for p in unlinked_list:
            is_exact = p.name.strip().upper() == raw
            if is_exact:
                has_exact = True
            cp = (
                CategoryPlayer.objects.filter(
                    Q(player=p) | Q(partner=p) | Q(roster=p)
                )
                .select_related('category__tournament')
                .order_by('-id')
                .first()
            )
            t_name = cp.category.tournament.name if cp and cp.category and cp.category.tournament else None
            if not t_name:
                last_m = (
                    Match.objects.filter(
                        Q(player_a=p) | Q(player_b=p) | Q(player_a2=p) | Q(player_b2=p),
                        tournament__isnull=False,
                    )
                    .select_related('tournament')
                    .order_by('-id')
                    .first()
                )
                t_name = last_m.tournament.name if last_m and last_m.tournament else None

            matches_payload.append({
                'player_id': p.id,
                'player_name': p.name,
                'club_id': p.club_id,
                'club_name': p.club.name,
                'tournament_name': t_name,
                'exact': is_exact,
            })
        matches_payload.sort(key=lambda item: (not item['exact'], item['player_name']))
        return JsonResponse({
            'status': 'unlinked_match',
            'normalized': raw,
            'has_exact': has_exact,
            'matches': matches_payload,
        })

    return JsonResponse({
        'status': 'available',
        'normalized': raw,
        'message': f'O nome "{raw}" está disponível!',
    })

@login_required
def api_court_agenda(request):
    court_id = request.GET.get('court_id')
    date_str = request.GET.get('date')
    
    if not court_id or not date_str:
        return JsonResponse({'error': 'Parâmetros inválidos'}, status=400)
        
    try:
        court = Court.objects.get(id=court_id)
        club = court.club
        req_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        weekday = req_date.weekday()
        
        # Obter open e close times do clube
        if weekday < 5:
            t_open, t_close = club.weekday_open, club.weekday_close
        elif weekday == 5:
            t_open, t_close = club.saturday_open, club.saturday_close
        else:
            t_open, t_close = club.sunday_open, club.sunday_close
            
        if not t_open or not t_close:
            return JsonResponse({'slots': []}) # Clube fechado neste dia
            
        # Buscar conflitos (jogos agendados nesta quadra neste dia)
        start_of_day = timezone.make_aware(datetime.combine(req_date, datetime.min.time()))
        end_of_day = timezone.make_aware(datetime.combine(req_date, datetime.max.time()))
        
        matches = Match.objects.filter(
            court=court,
            scheduled_datetime__range=(start_of_day, end_of_day),
            status__in=['pending', 'completed']
        )
        
        # Gerar slots a cada 30 minutos
        slots = []
        current_time = datetime.combine(req_date, t_open)
        end_time = datetime.combine(req_date, t_close)
        
        while current_time < end_time:
            slot_dt = timezone.make_aware(current_time)
            
            is_booked = False
            conflict_details = None
            
            for m in matches:
                if m.scheduled_datetime:
                    diff = abs((m.scheduled_datetime - slot_dt).total_seconds())
                    if diff < (90 * 60): # 90 minutos de intervalo de segurança
                        is_booked = True
                        conflict_details = f"{m.player_a.name if m.player_a else 'TBD'} vs {m.player_b.name if m.player_b else 'TBD'}"
                        break
                        
            slots.append({
                'time': current_time.strftime('%H:%M'),
                'is_booked': is_booked,
                'details': conflict_details if is_booked else None
            })
            
            current_time += timedelta(minutes=30)
            
        return JsonResponse({'slots': slots})
        
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

@login_required
def api_monthly_agenda(request):
    court_id = request.GET.get('court_id')
    year = request.GET.get('year')
    month = request.GET.get('month')
    
    if not court_id or not year or not month:
        return JsonResponse({'error': 'Parâmetros inválidos'}, status=400)
        
    try:
        court = Court.objects.get(id=court_id)
        year = int(year)
        month = int(month)
        
        # Calculate start and end of month
        start_date = datetime(year, month, 1).date()
        if month == 12:
            end_date = datetime(year + 1, 1, 1).date() - timedelta(days=1)
        else:
            end_date = datetime(year, month + 1, 1).date() - timedelta(days=1)
            
        start_dt = timezone.make_aware(datetime.combine(start_date, datetime.min.time()))
        end_dt = timezone.make_aware(datetime.combine(end_date, datetime.max.time()))
        
        matches = Match.objects.filter(
            court=court,
            scheduled_datetime__range=(start_dt, end_dt),
            status__in=['pending', 'completed']
        ).select_related('player_a', 'player_b')
        
        # Group by day
        days_data = {}
        for m in matches:
            if not m.scheduled_datetime: continue
            
            local_dt = timezone.localtime(m.scheduled_datetime)
            day = local_dt.day
            if day not in days_data:
                days_data[day] = []
                
            p1_name = m.player_a.name if m.player_a else "TBD"
            p2_name = m.player_b.name if m.player_b else "TBD"
                
            days_data[day].append({
                'id': m.id,
                'title': f"{p1_name} vs {p2_name}",
                'time': local_dt.strftime('%H:%M')
            })
            
        return JsonResponse({'days': days_data})
        
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

def club_landing_page(request):
    if request.method == 'POST':
        from .models import ClubLead
        name = request.POST.get('name')
        club_name = request.POST.get('club_name')
        phone = request.POST.get('phone')
        email = request.POST.get('email')
        
        if name and club_name and phone:
            ClubLead.objects.create(
                name=name,
                club_name=club_name,
                phone=phone,
                email=email
            )
            messages.success(request, 'Solicitação enviada com sucesso! Entraremos em contato em breve.')
            return redirect('club_landing_page')
        else:
            messages.error(request, 'Por favor, preencha os campos obrigatórios.')
            
    return render(request, 'presentation.html')


def api_uncontacted_leads_count(request):
    """Retorna o número de leads (ClubLead) que ainda não foram contatados. Apenas superusuários."""
    from django.http import JsonResponse
    if not request.user.is_authenticated or not request.user.is_superuser:
        return JsonResponse({'count': 0})
    from .models import ClubLead
    count = ClubLead.objects.filter(contacted=False).count()
    return JsonResponse({'count': count})


@login_required
def athlete_calendar(request):
    user = request.user

    my_profiles = user.player_profiles.all()
    active_profile = my_profiles.first()
    linked_club = active_profile.club if active_profile else None

    my_club_ids = list(set(p.club_id for p in my_profiles if p.club_id))
    my_clubs = Club.objects.filter(id__in=my_club_ids)
    courts = Court.objects.filter(
        club_id__in=my_club_ids
    ).filter(
        Q(is_ranking_court=True) | Q(is_friendly_court=True)
    ).select_related('club', 'department')

    # ──────────────────────────────────────────────────────────
    # POST: handle schedule_match / delete_schedule / edit_schedule
    # ──────────────────────────────────────────────────────────
    if request.method == 'POST':

        if 'create_calendar_friendly' in request.POST:
            from clubs.models import Department, Team, Tournament
            from clubs.teams_views import _check_schedule_conflict, _is_captain_of, _is_club_admin, _notify_user

            friendly_mode = (request.POST.get('friendly_mode') or 'simples').strip()
            club_id_post = (request.POST.get('friendly_club_id') or '').strip()
            dept_id_post = (request.POST.get('friendly_department_id') or '').strip()
            date_str = (request.POST.get('date') or '').strip()
            time_str = (request.POST.get('time') or '').strip()
            end_time_str = (request.POST.get('end_time') or '').strip()
            court_id = (request.POST.get('court') or '').strip()

            if not club_id_post.isdigit():
                messages.error(request, 'Selecione um clube/esporte válido.')
                return redirect('athlete_calendar')

            target_club = Club.objects.filter(id=int(club_id_post)).first()
            if not target_club or not target_club.allow_friendly_matches:
                messages.error(request, 'Amistosos não estão habilitados para este clube.')
                return redirect('athlete_calendar')
            if not target_club.allow_friendly_scheduling:
                messages.error(request, 'O agendamento de amistosos por atletas/capitães está desativado neste clube.')
                return redirect('athlete_calendar')

            target_dept = None
            if dept_id_post.isdigit():
                target_dept = Department.objects.filter(id=int(dept_id_post), club=target_club, is_active=True).first()

            try:
                scheduled_dt = timezone.make_aware(datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M"))
            except ValueError:
                messages.error(request, 'Data ou horário inválido.')
                return redirect('athlete_calendar')

            if scheduled_dt < timezone.now():
                messages.error(request, 'Não é possível agendar um jogo no passado.')
                return redirect('athlete_calendar')

            # Valida expediente do clube
            wd = scheduled_dt.weekday()
            open_t = target_club.sunday_open if wd == 6 else (target_club.saturday_open if wd == 5 else target_club.weekday_open)
            close_t = target_club.sunday_close if wd == 6 else (target_club.saturday_close if wd == 5 else target_club.weekday_close)
            if open_t and close_t:
                st = scheduled_dt.time()
                if st < open_t or st > close_t:
                    messages.error(request, f'Horário fora do expediente do clube ({open_t.strftime("%H:%M")} – {close_t.strftime("%H:%M")}).')
                    return redirect('athlete_calendar')

            # Valida quadra pertencente ao clube e esporte
            if not court_id.isdigit():
                messages.error(request, 'Selecione uma quadra / campo.')
                return redirect('athlete_calendar')
            court_obj = Court.for_context(target_club, department=target_dept, is_friendly_court=True).filter(id=int(court_id)).first()
            if not court_obj:
                messages.error(request, 'Este local de jogo não está disponível para amistosos neste esporte.')
                return redirect('athlete_calendar')

            duration = 90
            if end_time_str:
                try:
                    end_dt = timezone.make_aware(datetime.strptime(f"{date_str} {end_time_str}", "%Y-%m-%d %H:%M"))
                    diff_mins = int((end_dt - scheduled_dt).total_seconds() // 60)
                    if 30 <= diff_mins <= 240:
                        duration = diff_mins
                except ValueError:
                    pass

            has_conflict, conflict_msg = _check_schedule_conflict(court_obj, scheduled_dt, duration_minutes=duration)
            if has_conflict:
                messages.error(request, conflict_msg)
                return redirect('athlete_calendar')

            scoring = (request.POST.get('friendly_scoring_system') or '').strip()
            if scoring not in ('direct_score', 'sets_points', 'sets_games'):
                eff_st = target_dept.effective_sport_type if target_dept else 'individual'
                scoring = 'sets_games' if eff_st in ('individual', 'both') else 'direct_score'
            valid_set_formats = {code for _, opts in Tournament.SET_FORMATS for code, _ in opts}
            raw_sf = (request.POST.get('friendly_set_format') or '').strip()
            set_format = raw_sf if (scoring != 'direct_score' and raw_sf in valid_set_formats) else None

            my_club_profile = my_profiles.filter(club=target_club).first()

            if friendly_mode == 'simples':
                if not my_club_profile:
                    messages.error(request, 'Você precisa ter perfil de atleta vinculado a este clube.')
                    return redirect('athlete_calendar')
                pb_id = (request.POST.get('friendly_player_b_id') or '').strip()
                player_b = Player.objects.filter(id=pb_id, club=target_club).select_related('user').first() if pb_id.isdigit() else None
                if not player_b or player_b.id == my_club_profile.id:
                    messages.error(request, 'Selecione um atleta adversário válido.')
                    return redirect('athlete_calendar')
                if target_dept:
                    my_club_profile.departments.add(target_dept)
                    player_b.departments.add(target_dept)

                friendly = Match.objects.create(
                    club=target_club,
                    department=target_dept,
                    is_friendly=True,
                    friendly_status='pending_invite',
                    friendly_scoring_system=scoring,
                    friendly_set_format=set_format,
                    round_number=1,
                    phase='Amistoso Individual',
                    player_a=my_club_profile,
                    player_b=player_b,
                    proposed_datetime=scheduled_dt,
                    proposed_court=court_obj,
                    proposed_by=my_club_profile,
                    schedule_status='aguardando_adversario',
                    status='pending',
                )
                _notify_user(
                    user, player_b.user,
                    f"Convite de Amistoso: {my_club_profile.name} vs {player_b.name}",
                    f"{my_club_profile.name} convidou você para um amistoso em {scheduled_dt.strftime('%d/%m/%Y às %H:%M')} na {court_obj.name}. Acesse o Calendário ou Amistosos para aceitar!",
                    match=friendly,
                )
                messages.success(request, f'Convite e proposta de horário enviados para {player_b.name}!')
                return redirect('athlete_calendar')
            else:
                ta_id = (request.POST.get('friendly_team_a_id') or '').strip()
                tb_id = (request.POST.get('friendly_team_b_id') or '').strip()
                team_a = Team.objects.filter(id=ta_id, club=target_club, is_active=True).select_related('captain').first() if ta_id.isdigit() else None
                team_b = Team.objects.filter(id=tb_id, club=target_club, is_active=True).select_related('captain__user').first() if tb_id.isdigit() else None
                if not team_a or not team_b or team_a.id == team_b.id:
                    messages.error(request, 'Selecione sua equipe/dupla e um adversário válido.')
                    return redirect('athlete_calendar')
                is_member_of_captainless = (
                    team_a.captain_id is None
                    and team_a.team_memberships.filter(player__user=user).exists()
                )
                if not (_is_captain_of(user, team_a) or is_member_of_captainless or _is_club_admin(user, target_club)):
                    messages.error(request, 'Apenas o capitão pode agendar amistosos pela equipe/dupla.')
                    return redirect('athlete_calendar')
                if team_a.department_id and team_b.department_id and team_a.department_id != team_b.department_id:
                    messages.error(request, 'As duas equipes/duplas precisam ser do mesmo esporte.')
                    return redirect('athlete_calendar')

                eff_dept = target_dept or team_a.department or team_b.department
                friendly = Match.objects.create(
                    club=target_club,
                    department=eff_dept,
                    is_friendly=True,
                    friendly_status='pending_invite',
                    invited_by_team=team_a,
                    friendly_scoring_system=scoring,
                    friendly_set_format=set_format,
                    round_number=1,
                    phase='Amistoso',
                    team_a=team_a,
                    team_b=team_b,
                    proposed_datetime=scheduled_dt,
                    proposed_court=court_obj,
                    proposed_by=team_a.captain or my_club_profile,
                    schedule_status='aguardando_adversario',
                    status='pending',
                )
                _notify_user(
                    user, team_b.captain.user if team_b.captain else None,
                    f"Convite de Amistoso: {team_a.name} vs {team_b.name}",
                    f"{team_a.name} convidou {team_b.name} para um amistoso em {scheduled_dt.strftime('%d/%m/%Y às %H:%M')} na {court_obj.name}. Acesse o Calendário ou Amistosos para aceitar!",
                    match=friendly,
                )
                messages.success(request, f'Convite e proposta de horário enviados para {team_b.name}!')
                return redirect('athlete_calendar')

        elif 'schedule_match' in request.POST:
            match_id = request.POST.get('match_id')
            date_str = request.POST.get('date')
            time_str = request.POST.get('time')
            end_time_str = request.POST.get('end_time')
            court_id = request.POST.get('court')

            try:
                match = Match.objects.get(id=match_id)
                dt_str = f"{date_str} {time_str}"
                scheduled_dt = datetime.strptime(dt_str, "%Y-%m-%d %H:%M")
                scheduled_dt = timezone.make_aware(scheduled_dt)

                is_past_adjustment = False
                if match.schedule_status == 'agendado' and match.status == 'pending':
                    if scheduled_dt < timezone.now():
                        is_past_adjustment = True

                # Validação de Horário no Passado
                if scheduled_dt < timezone.now() and not is_past_adjustment:
                    messages.error(request, 'Não é possível agendar um jogo em um horário no passado.')
                    return redirect('athlete_calendar')

                # Validação de Departamento / Horário de Expediente
                if court_id:
                    try:
                        court_obj = Court.objects.select_related('club', 'department').get(id=court_id)
                        eff_club = match.effective_club
                        eff_dept = match.effective_department
                        if eff_club and not Court.for_context(eff_club, department=eff_dept).filter(id=court_obj.id).exists():
                            messages.error(request, 'Este local de jogo pertence a outro esporte e não pode ser usado nesta partida.')
                            return redirect('athlete_calendar')
                        club = court_obj.club
                        d = scheduled_dt.weekday()  # 0=Mon, 6=Sun
                        if d == 6:
                            open_t = club.sunday_open
                            close_t = club.sunday_close
                        elif d == 5:
                            open_t = club.saturday_open
                            close_t = club.saturday_close
                        else:
                            open_t = club.weekday_open
                            close_t = club.weekday_close

                        if open_t and close_t:
                            sched_time = scheduled_dt.time()
                            if sched_time < open_t or sched_time > close_t:
                                messages.error(request, f'Horário fora do expediente do clube ({open_t.strftime("%H:%M")} – {close_t.strftime("%H:%M")}).')
                                return redirect('athlete_calendar')
                    except Court.DoesNotExist:
                        pass

                end_dt = None
                if end_time_str:
                    end_dt_str = f"{date_str} {end_time_str}"
                    try:
                        end_dt = timezone.make_aware(datetime.strptime(end_dt_str, "%Y-%m-%d %H:%M"))
                    except ValueError:
                        pass
                
                # Calcular end_dt se não existir (para checagem de conflitos)
                check_end_dt = end_dt
                if not check_end_dt:
                    duration = match.tournament.match_duration if match.tournament and match.tournament.match_duration else 90
                    check_end_dt = scheduled_dt + timedelta(minutes=duration)

                # Checagem unificada de conflitos
                if court_id:
                    from clubs.teams_views import _check_schedule_conflict
                    court_for_check = Court.objects.filter(id=court_id).first()
                    dur_check = max(30, int((check_end_dt - scheduled_dt).total_seconds() // 60)) if check_end_dt else 90
                    has_conflict, conflict_msg = _check_schedule_conflict(
                        court_for_check, scheduled_dt, duration_minutes=dur_check, exclude_match_id=match.id
                    )
                    if has_conflict:
                        messages.error(request, conflict_msg)
                        return redirect('athlete_calendar')

                # Nova regra: Ajuste de data no passado para jogo já aceito e pendente
                is_past_adjustment = False
                if match.schedule_status == 'agendado' and match.status == 'pending':
                    if scheduled_dt < timezone.now():
                        is_past_adjustment = True
                        
                if is_past_adjustment:
                    match.scheduled_datetime = scheduled_dt
                    if court_id:
                        match.court_id = court_id
                    match.save()
                    
                    # Notify opponent about the adjustment
                    opponent = match.player_b if match.player_a and match.player_a.user_id == user.id else match.player_a
                    if opponent and opponent.user:
                        from core.models import Message
                        Message.objects.create(
                            sender=user,
                            recipient=opponent.user,
                            subject="Ajuste de Horário",
                            body=f"{active_profile.name} ajustou o horário do jogo {match.tournament.name if match.tournament else 'Amistoso'} para a data/hora real em que ocorreu: {scheduled_dt.strftime('%d/%m/%Y às %H:%M')}.",
                            related_match=match
                        )

                    messages.success(request, 'Horário do jogo ajustado com sucesso.')
                    return redirect('athlete_calendar')

                is_reschedule = match.schedule_status in ['agendado', 'aguardando_adversario']

                # Delete old pending schedule/reschedule messages
                from core.models import Message
                Message.objects.filter(
                    related_match=match,
                    subject__in=["Proposta de Agendamento", "Reagendamento Proposto"]
                ).delete()

                # Clear old scheduled data
                match.scheduled_datetime = None
                match.court = None

                # Save new proposal
                from clubs.teams_views import _is_match_captain, _opponent_user_for_match
                _, _, opp_team_s, actor_player_s = _is_match_captain(user, match)
                if not actor_player_s:
                    actor_player_s = (
                        match.player_a if match.player_a and match.player_a.user_id == user.id
                        else (match.player_b if match.player_b and match.player_b.user_id == user.id else active_profile)
                    )
                match.proposed_datetime = scheduled_dt
                if court_id:
                    match.proposed_court_id = court_id
                match.proposed_by = actor_player_s
                match.schedule_status = 'aguardando_adversario'
                match.save()

                # Notify opponent (individual, duplas ou equipes)
                opp_user_s = _opponent_user_for_match(match, actor_player_s, opp_team_s)
                if not opp_user_s:
                    opponent = match.player_b if match.player_a and match.player_a.user_id == user.id else match.player_a
                    opp_user_s = opponent.user if opponent else None
                if opp_user_s and opp_user_s.id != user.id:
                    court_obj_name = ''
                    if court_id:
                        try:
                            court_obj_name = Court.objects.get(id=court_id).name
                        except Court.DoesNotExist:
                            pass
                    tourn = match.tournament
                    actor_name_s = actor_player_s.name if actor_player_s else user.get_full_name() or user.username
                    if is_reschedule:
                        subject = "Reagendamento Proposto"
                        body = (
                            f"{actor_name_s} está propondo um REAGENDAMENTO do jogo "
                            f"{tourn.name if tourn else 'Amistoso'} "
                            f"{'(Rodada ' + str(match.round_number) + ')' if tourn else ''}. "
                            f"Nova proposta: {scheduled_dt.strftime('%d/%m/%Y às %H:%M')}"
                            f"{' na ' + court_obj_name if court_obj_name else ''}. "
                            f"O agendamento anterior foi cancelado. "
                            f"Vá para o novo agendamento clicando no botão abaixo."
                        )
                    else:
                        subject = "Proposta de Agendamento"
                        body = (
                            f"{actor_name_s} propôs agendar o jogo "
                            f"{tourn.name if tourn else 'Amistoso'} "
                            f"{'(Rodada ' + str(match.round_number) + ')' if tourn else ''} "
                            f"para o dia {scheduled_dt.strftime('%d/%m/%Y às %H:%M')}"
                            f"{' na ' + court_obj_name if court_obj_name else ''}. "
                            f"Vá para o novo agendamento clicando no botão abaixo."
                        )
                    Message.objects.create(
                        sender=user,
                        recipient=opp_user_s,
                        subject=subject,
                        body=body,
                        related_match=match
                    )

                if is_reschedule:
                    messages.success(request, 'Reagendamento proposto! O adversário foi notificado para confirmar.')
                else:
                    messages.success(request, 'Proposta de agendamento enviada com sucesso ao seu adversário!')

            except Match.DoesNotExist:
                messages.error(request, 'Jogo não encontrado.')
            except Exception as e:
                messages.error(request, f'Erro: {str(e)}')

            return redirect('athlete_calendar')

        elif 'accept_schedule' in request.POST:
            match_id = request.POST.get('match_id')
            try:
                from clubs.teams_views import _check_schedule_conflict, _is_match_captain
                match = Match.objects.select_related(
                    'tournament__club', 'club', 'department',
                    'player_a__user', 'player_b__user',
                    'team_a__captain__user', 'team_b__captain__user',
                    'proposed_court', 'proposed_by__user',
                ).get(id=match_id)

                # Marcar mensagens relacionadas como lidas
                from core.models import Message
                Message.objects.filter(related_match=match, recipient=user, is_read=False).update(is_read=True)

                is_cap_or_friendly, _, _, actor_p = _is_match_captain(user, match)
                is_direct_player = (
                    (match.player_a and match.player_a.user_id == user.id)
                    or (match.player_b and match.player_b.user_id == user.id)
                )
                if not (is_cap_or_friendly or is_direct_player):
                    messages.error(request, 'Permissão negada.')
                    return redirect('athlete_calendar')

                actor_profile = actor_p or (
                    match.player_a if match.player_a and match.player_a.user_id == user.id
                    else (match.player_b if match.player_b and match.player_b.user_id == user.id else active_profile)
                )

                if match.schedule_status != 'aguardando_adversario':
                    messages.error(request, 'Não há proposta pendente para este jogo.')
                    return redirect('athlete_calendar')

                duration = match.tournament.match_duration if match.tournament and match.tournament.match_duration else 90
                has_conflict, conflict_msg = _check_schedule_conflict(
                    match.proposed_court, match.proposed_datetime, duration_minutes=duration, exclude_match_id=match.id
                )

                if has_conflict:
                    messages.error(request, conflict_msg)
                else:
                    match.scheduled_datetime = match.proposed_datetime
                    match.court = match.proposed_court
                    match.schedule_status = 'agendado'
                    if match.is_friendly and match.friendly_status == 'pending_invite':
                        match.friendly_status = 'accepted'
                    match.save()

                    if match.proposed_by and match.proposed_by.user and match.proposed_by.user_id != user.id:
                        local_dt = timezone.localtime(match.scheduled_datetime)
                        evt_name = match.tournament.name if match.tournament_id else 'Amistoso'
                        club_nm = match.effective_club.name if match.effective_club else ''
                        actor_nm = actor_profile.name if actor_profile else user.username
                        Message.objects.create(
                            sender=user,
                            recipient=match.proposed_by.user,
                            subject="Agendamento Aceito!",
                            body=f"{actor_nm} aceitou sua proposta! O jogo {evt_name} ({club_nm}) foi marcado para {local_dt.strftime('%d/%m/%Y às %H:%M')} na {match.court.name if match.court else ''}.",
                            related_match=match
                        )
                    messages.success(request, 'Agendamento confirmado com sucesso!')
            except Match.DoesNotExist:
                messages.error(request, 'Jogo não encontrado.')
            except Exception as e:
                messages.error(request, f'Erro: {str(e)}')

            return redirect('athlete_calendar')
            
        elif 'submit_result' in request.POST:
            match_id = request.POST.get('match_id')
            try:
                match = Match.objects.get(id=match_id)
                active_profile = match.player_a if match.player_a and match.player_a.user_id == user.id else (match.player_b if match.player_b and match.player_b.user_id == user.id else active_profile)
                
                # Marcar mensagens relacionadas como lidas
                from core.models import Message
                Message.objects.filter(related_match=match, recipient=user, is_read=False).update(is_read=True)
                
                # Verifica se o usuário é um dos jogadores e se o jogo está pendente
                if active_profile not in [match.player_a, match.player_b] or match.status != 'pending':
                    messages.error(request, 'Não é possível lançar resultado para este jogo.')
                    return redirect('athlete_calendar')
                
                # Monta o JSON com as parciais propostas
                proposed = {
                    'sets_a': request.POST.get('sets_a'), 'sets_b': request.POST.get('sets_b'),
                    'set1_a': request.POST.get('set1_a'), 'set1_b': request.POST.get('set1_b'),
                    'set2_a': request.POST.get('set2_a'), 'set2_b': request.POST.get('set2_b'),
                    'set3_a': request.POST.get('set3_a'), 'set3_b': request.POST.get('set3_b'),
                    'set4_a': request.POST.get('set4_a'), 'set4_b': request.POST.get('set4_b'),
                    'set5_a': request.POST.get('set5_a'), 'set5_b': request.POST.get('set5_b'),
                }
                
                # Limpa valores vazios e converte pra int
                for k, v in proposed.items():
                    proposed[k] = int(v) if v else None
                    
                # Validação de placar incompleto
                sets_a = proposed.get('sets_a') or 0
                sets_b = proposed.get('sets_b') or 0
                
                has_games = any(proposed.get(f'set{i}_{p}') is not None for i in range(1,6) for p in ['a','b'])
                if has_games:
                    sa = 0
                    sb = 0
                    for i in range(1, 6):
                        ga = proposed.get(f'set{i}_a')
                        gb = proposed.get(f'set{i}_b')
                        if ga is not None and gb is not None:
                            if ga > gb: sa += 1
                            elif gb > ga: sb += 1
                    sets_a = sa
                    sets_b = sb

                sets_to_win = match.tournament.sets_to_win if match.tournament else 2
                
                if sets_a < sets_to_win and sets_b < sets_to_win:
                    messages.error(request, f'Placar inválido: o vencedor precisa de pelo menos {sets_to_win} sets para encerrar a partida (ex: W.O. deve ser lançado como {sets_to_win} a 0).')
                    return redirect('athlete_calendar')
                    
                is_future_adjustment = request.POST.get('is_future_adjustment') == 'true'
                if is_future_adjustment:
                    adj_date = request.POST.get('adjustment_date')
                    adj_time = request.POST.get('adjustment_time')
                    adj_court = request.POST.get('adjustment_court')
                    if adj_date and adj_time:
                        dt_str = f"{adj_date} {adj_time}"
                        scheduled_dt = datetime.strptime(dt_str, "%Y-%m-%d %H:%M")
                        match.scheduled_datetime = timezone.make_aware(scheduled_dt)
                    if adj_court:
                        match.court_id = adj_court
                    
                match.proposed_result_json = proposed
                match.result_status = 'pending_approval'
                match.reported_by = active_profile
                match.save()
                
                # Envia mensagem para o adversário
                opponent = match.player_b if match.player_a and match.player_a.user_id == user.id else match.player_a
                if opponent and opponent.user:
                    from core.models import Message
                    Message.objects.create(
                        sender=user,
                        recipient=opponent.user,
                        subject="Novo Resultado Lançado",
                        body=f"{active_profile.name} propôs o resultado do jogo {match.tournament.name} do {match.tournament.club.name} (Rodada {match.round_number}). Por favor, avalie esta proposta abaixo (Aceitar ou Recusar e Propor Novo).",
                        related_match=match
                    )
                
                messages.success(request, 'Resultado lançado! Aguardando aprovação do adversário.')
            except Exception as e:
                messages.error(request, f'Erro ao lançar resultado: {str(e)}')
            return redirect('athlete_calendar')
            
        elif 'accept_result' in request.POST:
            match_id = request.POST.get('match_id')
            try:
                match = Match.objects.get(id=match_id)
                active_profile = match.player_a if match.player_a and match.player_a.user_id == user.id else (match.player_b if match.player_b and match.player_b.user_id == user.id else active_profile)
                # Marcar mensagens relacionadas como lidas
                from core.models import Message
                Message.objects.filter(related_match=match, recipient=user, is_read=False).update(is_read=True)
                
                if active_profile not in [match.player_a, match.player_b] or match.result_status != 'pending_approval' or match.reported_by == active_profile:
                    messages.error(request, 'Você não pode aceitar este resultado.')
                    return redirect('athlete_calendar')
                
                proposed = match.proposed_result_json or {}
                
                # Transfere os valores do JSON para os campos reais do modelo
                match.sets_a = proposed.get('sets_a')
                match.sets_b = proposed.get('sets_b')
                match.set1_a = proposed.get('set1_a')
                match.set1_b = proposed.get('set1_b')
                match.set2_a = proposed.get('set2_a')
                match.set2_b = proposed.get('set2_b')
                match.set3_a = proposed.get('set3_a')
                match.set3_b = proposed.get('set3_b')
                match.set4_a = proposed.get('set4_a')
                match.set4_b = proposed.get('set4_b')
                match.set5_a = proposed.get('set5_a')
                match.set5_b = proposed.get('set5_b')
                
                match.result_status = 'approved'
                match.save() # Isso vai acionar o cálculo automático de sets e status no models.py
                
                # Mensagem de confirmação pro lançador original
                if match.reported_by and match.reported_by.user:
                    from core.models import Message
                    Message.objects.create(
                        sender=user,
                        recipient=match.reported_by.user,
                        subject="Resultado Aceito",
                        body=f"{active_profile.name} aceitou o resultado do jogo {match.tournament.name} (Rodada {match.round_number}). O jogo foi finalizado e os pontos computados.",
                        related_match=match
                    )
                    
                messages.success(request, 'Resultado aceito e jogo finalizado!')
            except Exception as e:
                messages.error(request, f'Erro ao aceitar resultado: {str(e)}')
            return redirect('athlete_calendar')


        elif 'delete_schedule' in request.POST:
            match_id = request.POST.get('match_id')
            try:
                match = Match.objects.get(id=match_id)
                match.scheduled_datetime = None
                match.proposed_datetime = None
                match.proposed_court = None
                match.schedule_status = 'unagendado'
                match.save()
                messages.success(request, 'Agendamento excluído com sucesso.')
            except Match.DoesNotExist:
                messages.error(request, 'Jogo não encontrado.')
            except Exception as e:
                messages.error(request, f'Erro: {str(e)}')
            return redirect('athlete_calendar')

    # ──────────────────────────────────────────────────────────
    # GET: build context
    # ──────────────────────────────────────────────────────────
    my_profile_ids = set(p.id for p in my_profiles)
    from clubs.models import Team
    my_team_ids = set(
        Team.objects.filter(
            Q(captain_id__in=my_profile_ids) | Q(team_memberships__player_id__in=my_profile_ids),
            is_active=True
        ).values_list('id', flat=True)
    ) if my_profile_ids else set()
    my_captained_team_ids = set(
        Team.objects.filter(captain_id__in=my_profile_ids, is_active=True).values_list('id', flat=True)
    ) if my_profile_ids else set()

    # User's own matches (simples + duplas + partidas das equipes do atleta; oculta chaveamento não publicado e amistosos recusados)
    my_matches = Match.objects.filter(
        Q(player_a__in=my_profile_ids) | Q(player_a2__in=my_profile_ids) |
        Q(player_b__in=my_profile_ids) | Q(player_b2__in=my_profile_ids) |
        Q(team_a_id__in=my_team_ids) | Q(team_b_id__in=my_team_ids)
    ).exclude(
        Q(tournament__hide_brackets=True) | Q(friendly_status='declined')
    ).select_related(
        'tournament', 'tournament__club', 'club', 'department', 'category',
        'player_a', 'player_a2', 'player_b', 'player_b2', 'team_a', 'team_b', 'court', 'proposed_court', 'winner', 'winner_2', 'winner_team'
    ).order_by('-tournament__current_round', 'round_number') if (my_profile_ids or my_team_ids) else Match.objects.none()

    # All scheduled matches at user's clubs (for occupation view; oculta programação/chaveamento não publicado)
    all_club_matches = Match.objects.filter(
        (Q(tournament__club_id__in=my_club_ids) | Q(is_friendly=True, club_id__in=my_club_ids, friendly_status__in=['pending_invite', 'accepted'])) &
        (Q(scheduled_datetime__isnull=False) | Q(proposed_datetime__isnull=False))
    ).exclude(
        Q(tournament__hide_schedule=True) | Q(tournament__hide_brackets=True)
    ).select_related(
        'tournament', 'tournament__club', 'club', 'department', 'category',
        'player_a', 'player_a2', 'player_b', 'player_b2', 'team_a', 'team_b', 'court', 'proposed_court', 'winner', 'winner_2', 'winner_team'
    )

    def _can_user_schedule_match(m):
        if m.is_team_match:
            is_cap = (m.team_a_id in my_captained_team_ids) or (m.team_b_id in my_captained_team_ids)
            return is_cap and m.can_captains_schedule
        return m.tournament.allow_player_scheduling if m.tournament else True

    def _can_user_report_match(m):
        if m.is_team_match:
            is_cap = (m.team_a_id in my_captained_team_ids) or (m.team_b_id in my_captained_team_ids)
            return is_cap and m.can_captains_report_result
        return m.tournament.allow_player_results if m.tournament else True

    # Standby matches: current round, not scheduled, not Bye
    standby_matches = []
    future_matches = []
    if active_profile or my_team_ids:
        for m in my_matches:
            if m.is_friendly and m.friendly_status != 'accepted':
                continue
            if m.schedule_status not in ['pendente', 'unagendado']:
                continue
            if m.status == 'completed' or (m.tournament and m.tournament.is_finished):
                continue
            p1_name = m.participant_a_name if (m.team_a_id or m.player_a_id) else 'A definir'
            p2_name = m.participant_b_name if (m.team_b_id or m.player_b_id) else 'A definir'
            
            if 'bye' in p1_name.lower() or 'bye' in p2_name.lower():
                continue
            is_side_a = (m.team_a_id in my_team_ids) if m.is_team_match else (m.player_a_id in my_profile_ids or m.player_a2_id in my_profile_ids)
            adversary = p2_name if is_side_a else p1_name
            eff_club = m.effective_club
            eff_dept = m.effective_department
            
            match_data = {
                'id': m.id,
                'title': f"{p1_name} vs {p2_name}",
                'adversary': adversary,
                'tournament': m.tournament.name if m.tournament else ('Amistoso' if m.is_friendly else ''),
                'round': m.round_number if hasattr(m, 'round_number') else '',
                'club_name': eff_club.name if eff_club else '',
                'duration': m.tournament.match_duration if m.tournament and m.tournament.match_duration else 90,
                'club_id': eff_club.id if eff_club else None,
                'department_id': eff_dept.id if eff_dept else None,
                'allow_player_scheduling': _can_user_schedule_match(m),
                'is_team_match': m.is_team_match,
            }
            
            if m.tournament and m.round_number != m.tournament.current_round:
                future_matches.append(match_data)
            else:
                standby_matches.append(match_data)

    def _format_direct_score_str(m, p1_name, p2_name):
        winner_name = m.winner_team.name if m.winner_team else (m.winner.name if m.winner else None)
        if m.wo_a or m.wo_b:
            return f"VITÓRIA de {winner_name} por W.O." if winner_name else "Finalizado por W.O."
        if m.score_a is not None and m.score_b is not None:
            placar = f"{p1_name} {m.score_a} x {m.score_b} {p2_name}"
            if m.penalties_a is not None and m.penalties_b is not None:
                placar += f" ({m.penalties_a}-{m.penalties_b} pên.)"
                if winner_name:
                    return f"VITÓRIA de {winner_name} nos pênaltis | {placar}"
            elif m.extra_time:
                placar += " (prorr.)"
            if winner_name:
                return f"VITÓRIA de {winner_name} | {placar}"
            return f"EMPATE | {placar}"
        return m.score_display or "Finalizado"

    # Build matches_json (user's own matches for calendar display)
    matches_json = []
    for m in my_matches:
        if m.tournament and m.tournament.hide_schedule:
            continue
        dt = m.scheduled_datetime if m.scheduled_datetime else m.proposed_datetime
        if not dt:
            continue
        court = m.court if m.court else m.proposed_court
        court_name_str = f' na {court.name}' if court else ''
        tourn_name = m.tournament.name if m.tournament else 'Amistoso'
        eff_club = m.effective_club
        club_name = eff_club.name if eff_club else (linked_club.name if linked_club else '')
        if m.schedule_status in ['agendado', 'aguardando_adversario']:
            status_display = m.schedule_status.upper().replace('_', ' ')
        else:
            status_display = 'AGENDADO PELO ADM'

        round_info = ""
        if m.tournament:
            if getattr(m, 'phase', None):
                round_info = f" // {m.phase}"
            elif getattr(m, 'round_number', None):
                round_info = f" // Rodada {m.round_number}"

        p1_name = m.participant_a_name if (m.team_a_id or m.player_a_id) else 'A definir'
        p2_name = m.participant_b_name if (m.team_b_id or m.player_b_id) else 'A definir'
        title = f"{p1_name} vs {p2_name} // {tourn_name}{round_info} // {club_name}"
        duration = m.tournament.match_duration if m.tournament and m.tournament.match_duration else 90
        local_dt = timezone.localtime(dt)
        
        is_completed = m.status == 'completed'
        score_str = ""
        date_str_br = local_dt.strftime('%d/%m/%Y')
        if is_completed:
            if m.effective_scoring_system == 'direct_score':
                score_str = _format_direct_score_str(m, p1_name, p2_name)
            else:
                winner_name = (
                    m.winner_team.name if m.winner_team
                    else (f"{m.winner.name} / {m.winner_2.name}" if (m.winner and m.winner_2) else (m.winner.name if m.winner else "Desconhecido"))
                )
                sets_scores = []
                for a, b in [(m.set1_a, m.set1_b), (m.set2_a, m.set2_b), (m.set3_a, m.set3_b), (m.set4_a, m.set4_b), (m.set5_a, m.set5_b)]:
                    if a is not None and b is not None:
                        sets_scores.append(f"{a}-{b}")
                score_text = ", ".join(sets_scores)
                
                if score_text and m.sets_a is not None and m.sets_b is not None:
                    score_str = f"VITÓRIA de {winner_name} por {m.sets_a}x{m.sets_b} | {score_text}"
                elif m.sets_a is not None and m.sets_b is not None:
                    score_str = f"VITÓRIA de {winner_name} por {m.sets_a}x{m.sets_b}"
                else:
                    score_str = f"VITÓRIA de {winner_name} por W.O."
            
        is_side_a = (m.team_a_id in my_team_ids) if m.is_team_match else (m.player_a_id in my_profile_ids)
        matches_json.append({
            'id': m.id,
            'title': title,
            'status_display': status_display,
            'start': local_dt.isoformat(),
            'end': (local_dt + timedelta(minutes=duration)).isoformat(),
            'status': m.schedule_status,
            'match_status': m.status,
            'is_mine': True,
            'is_completed': is_completed,
            'score_str': score_str,
            'date_str_br': date_str_br,
            'court_id': court.id if court else None,
            'court_name': court.name if court else '',
            'tournament': tourn_name,
            'club_id': eff_club.id if eff_club else None,
            'highlight_color': (eff_club.highlight_color or '').strip() if eff_club else '',
            'duration': duration,
            'adversary': p2_name if is_side_a else p1_name,
            'can_accept': m.schedule_status == 'aguardando_adversario' and m.proposed_by_id and m.proposed_by_id not in my_profile_ids and _can_user_schedule_match(m),
            'allow_player_scheduling': _can_user_schedule_match(m),
            'allow_player_results': _can_user_report_match(m),
            'is_tournament_finished': m.tournament.is_finished if m.tournament else False,
            'result_status': m.result_status,
            'reported_by_me': m.reported_by_id in my_profile_ids,
            'is_team_match': m.is_team_match,
        })

    # Build all_matches_json (all club matches for occupation display)
    all_matches_json = []
    for m in all_club_matches:
        is_mine = (
            m.player_a_id in my_profile_ids or m.player_a2_id in my_profile_ids or
            m.player_b_id in my_profile_ids or m.player_b2_id in my_profile_ids or
            m.team_a_id in my_team_ids or m.team_b_id in my_team_ids
        )
        dt = m.scheduled_datetime if m.scheduled_datetime else m.proposed_datetime
        if not dt:
            continue
        court = m.court if m.court else m.proposed_court
        tourn_name = m.tournament.name if m.tournament else 'Amistoso'
        eff_club = m.effective_club
        club_name = eff_club.name if eff_club else ''
        if m.schedule_status in ['agendado', 'aguardando_adversario']:
            status_display = m.schedule_status.upper().replace('_', ' ')
        else:
            status_display = 'AGENDADO PELO ADM'

        round_info = ""
        if m.tournament:
            if getattr(m, 'phase', None):
                round_info = f" // {m.phase}"
            elif getattr(m, 'round_number', None):
                round_info = f" // Rodada {m.round_number}"
        pa_name = m.participant_a_name if (m.team_a_id or m.player_a_id) else "A definir"
        pb_name = m.participant_b_name if (m.team_b_id or m.player_b_id) else "A definir"
        title = f"{pa_name} vs {pb_name} // {tourn_name}{round_info} // {club_name}"
        duration = m.tournament.match_duration if m.tournament and m.tournament.match_duration else 90
        local_dt = timezone.localtime(dt)
        
        is_completed = m.status == 'completed'
        score_str = ""
        date_str_br = local_dt.strftime('%d/%m/%Y')
        if is_completed:
            if m.effective_scoring_system == 'direct_score':
                score_str = _format_direct_score_str(m, pa_name, pb_name)
            else:
                winner_name = (
                    m.winner_team.name if m.winner_team
                    else (f"{m.winner.name} / {m.winner_2.name}" if (m.winner and m.winner_2) else (m.winner.name if m.winner else "Desconhecido"))
                )
                sets_scores = []
                for a, b in [(m.set1_a, m.set1_b), (m.set2_a, m.set2_b), (m.set3_a, m.set3_b), (m.set4_a, m.set4_b), (m.set5_a, m.set5_b)]:
                    if a is not None and b is not None:
                        sets_scores.append(f"{a}-{b}")
                score_text = ", ".join(sets_scores)
                
                if score_text and m.sets_a is not None and m.sets_b is not None:
                    score_str = f"VITÓRIA de {winner_name} por {m.sets_a}x{m.sets_b} | {score_text}"
                elif m.sets_a is not None and m.sets_b is not None:
                    score_str = f"VITÓRIA de {winner_name} por {m.sets_a}x{m.sets_b}"
                else:
                    score_str = f"VITÓRIA de {winner_name} por W.O."
            
        all_matches_json.append({
            'id': m.id,
            'title': title,
            'status_display': status_display,
            'start': local_dt.isoformat(),
            'end': (local_dt + timedelta(minutes=duration)).isoformat(),
            'status': m.schedule_status,
            'match_status': m.status,
            'is_mine': is_mine,
            'is_completed': is_completed,
            'score_str': score_str,
            'date_str_br': date_str_br,
            'court_id': court.id if court else None,
            'court_name': court.name if court else '',
            'club_id': eff_club.id if eff_club else None,
            'club_name': club_name,
            'highlight_color': (eff_club.highlight_color or '').strip() if eff_club else '',
            'duration': duration,
            'can_accept': m.schedule_status == 'aguardando_adversario' and m.proposed_by_id and m.proposed_by_id not in my_profile_ids and _can_user_schedule_match(m),
            'allow_player_scheduling': _can_user_schedule_match(m),
            'allow_player_results': _can_user_report_match(m),
            'result_status': m.result_status,
            'reported_by_me': m.reported_by_id in my_profile_ids,
            'is_team_match': m.is_team_match,
        })

    # Club opening hours & visual highlight color for frontend
    clubs_hours_json = {}
    for c in Club.objects.filter(id__in=my_club_ids):
        clubs_hours_json[c.id] = {
            'highlight_color': (c.highlight_color or '').strip(),
            'weekday_open': c.weekday_open.strftime('%H:%M') if c.weekday_open else None,
            'weekday_close': c.weekday_close.strftime('%H:%M') if c.weekday_close else None,
            'saturday_open': c.saturday_open.strftime('%H:%M') if hasattr(c, 'saturday_open') and c.saturday_open else None,
            'saturday_close': c.saturday_close.strftime('%H:%M') if hasattr(c, 'saturday_close') and c.saturday_close else None,
            'sunday_open': c.sunday_open.strftime('%H:%M') if hasattr(c, 'sunday_open') and c.sunday_open else None,
            'sunday_close': c.sunday_close.strftime('%H:%M') if hasattr(c, 'sunday_close') and c.sunday_close else None,
        }

    # Dados para criação de Novo Amistoso direto pelo modal do Calendário (Simples, Duplas e Equipes)
    from clubs.models import Department, Tournament as ClubTournament
    calendar_friendly_contexts = []
    friendly_clubs = list(
        Club.objects.filter(id__in=my_club_ids, allow_friendly_matches=True, allow_friendly_scheduling=True)
        .prefetch_related('departments')
        .order_by('name')
    )
    my_profiles_by_club = {p.club_id: p for p in my_profiles}

    for fc in friendly_clubs:
        my_p = my_profiles_by_club.get(fc.id)
        active_depts = [d for d in fc.departments.all() if d.is_active]
        dept_targets = active_depts if active_depts else [None]
        for dept in dept_targets:
            eff_st = dept.effective_sport_type if dept else 'individual'
            is_indiv = eff_st in ('individual', 'both')
            athletes_list = []
            if is_indiv and my_p:
                ath_qs = Player.for_department(fc, dept).exclude(id=my_p.id).exclude(name__icontains='bye').exclude(name__icontains='folga')
                athletes_list = [{'id': a.id, 'name': a.name} for a in ath_qs]

            teams_qs = Team.objects.filter(club=fc, is_active=True)
            if dept:
                teams_qs = teams_qs.filter(department=dept)
            all_ctx_teams = list(teams_qs.order_by('name'))
            my_cap_ctx = [
                {'id': tm.id, 'name': tm.name, 'team_type': tm.team_type}
                for tm in all_ctx_teams
                if (
                    tm.id in my_captained_team_ids
                    or (tm.captain_id is None and tm.id in my_team_ids)
                    or user.is_superuser
                )
            ]
            opp_ctx_teams = [
                {'id': tm.id, 'name': tm.name, 'team_type': tm.team_type}
                for tm in all_ctx_teams
            ]
            if not my_p and not my_cap_ctx:
                continue
            has_equipes = any(t['team_type'] == 'equipe' for t in opp_ctx_teams)
            has_duplas = any(t['team_type'] == 'dupla' for t in opp_ctx_teams)
            my_teams_url = reverse('clubs:my_teams') + (f'?esporte={dept.id}' if dept else '')
            scoring_opts = (
                [{'value': code, 'label': lbl} for code, lbl in dept.allowed_scoring_systems]
                if dept else [
                    {'value': 'sets_games', 'label': 'Sets com Games'},
                    {'value': 'sets_points', 'label': 'Sets por Pontos'},
                    {'value': 'direct_score', 'label': 'Placar Direto (Gols / Pontos)'},
                ]
            )
            label = f"{fc.name} — {dept.name}" if dept else fc.name
            calendar_friendly_contexts.append({
                'key': f"{fc.id}_{dept.id if dept else 0}",
                'label': label,
                'club_id': fc.id,
                'club_name': fc.name,
                'dept_id': dept.id if dept else None,
                'dept_name': dept.name if dept else '',
                'sport_type': eff_st,
                'is_individual': is_indiv,
                'can_simples': bool(is_indiv and my_p),
                'can_teams': bool(my_cap_ctx),
                'has_equipes': has_equipes,
                'has_duplas': has_duplas,
                'scoring_options': scoring_opts,
                'my_teams_url': my_teams_url,
                'my_player_name': my_p.name if my_p else '',
                'athletes': athletes_list,
                'my_teams': my_cap_ctx,
                'opp_teams': opp_ctx_teams,
            })

    from core.models import SiteConfiguration
    site_cfg = SiteConfiguration.objects.first()
    default_highlight_color = (site_cfg.highlight_color.strip() if site_cfg and site_cfg.highlight_color else '#3b82f6')

    context = {
        'my_profiles': my_profiles,
        'active_profile': active_profile,
        'linked_club': linked_club,
        'my_clubs': my_clubs,
        'courts': courts,
        'matches_json': json.dumps(matches_json),
        'all_matches_json': json.dumps(all_matches_json),
        'standby_matches': standby_matches,
        'standby_matches_json': json.dumps(standby_matches),
        'future_matches_json': json.dumps(future_matches),
        'clubs_hours_json': json.dumps(clubs_hours_json),
        'default_highlight_color': default_highlight_color,
        'calendar_friendly_contexts': calendar_friendly_contexts,
        'calendar_friendly_contexts_json': json.dumps(calendar_friendly_contexts),
        'set_format_groups': ClubTournament.SET_FORMATS,
    }
    return render(request, 'athlete_calendar.html', context)

@login_required
def athlete_stats(request):
    if hasattr(request.user, 'role') and request.user.role == 'club_admin':
        return redirect('club_dashboard')

    my_profiles = getattr(request.user, 'player_profiles', None)
    if not my_profiles or not my_profiles.exists():
        from django.contrib import messages
        messages.info(request, "Você ainda não possui um perfil de atleta vinculado.")
        return redirect('home')

    from django.db.models import Q, Sum
    from clubs.models import Match, CategoryPlayer, Tournament, Department, Team, MatchGoalScorer
    import json
    import re

    all_profiles = list(my_profiles.select_related('club').all())
    profile_id = request.GET.get('profile_id', '').strip()
    if profile_id:
        active_profiles = [get_object_or_404(Player, id=profile_id, user=request.user)]
        active_profile = active_profiles[0]
    else:
        active_profiles = all_profiles
        active_profile = active_profiles[0] if active_profiles else None

    active_club_ids = [p.club_id for p in active_profiles if p.club_id]
    multi_club_view = len(set(active_club_ids)) > 1

    active_profile_ids = {p.id for p in active_profiles}
    user_teams = list(
        Team.objects.filter(
            Q(captain__in=active_profiles) | Q(team_memberships__player__in=active_profiles)
        )
        .filter(club_id__in=active_club_ids)
        .select_related('club', 'department')
        .distinct()
    )
    user_team_ids = {t.id for t in user_teams}

    match_q = (
        Q(player_a__in=active_profiles)
        | Q(player_a2__in=active_profiles)
        | Q(player_b__in=active_profiles)
        | Q(player_b2__in=active_profiles)
    )
    if user_teams:
        match_q |= Q(team_a__in=user_teams) | Q(team_b__in=user_teams)

    all_user_matches_qs = (
        Match.objects.filter(match_q)
        .select_related(
            'tournament', 'tournament__club', 'tournament__department',
            'club', 'department', 'category',
            'player_a', 'player_a2', 'player_b', 'player_b2',
            'team_a', 'team_b', 'winner', 'winner_team',
        )
        .distinct()
        .order_by('-id')
    )

    # Apenas esportes que o atleta realmente pratica (perfil, equipes, jogos ou competições)
    cp_base_q = (
        Q(player__in=active_profiles)
        | Q(partner__in=active_profiles)
        | Q(roster__in=active_profiles)
    )
    if user_teams:
        cp_base_q |= Q(team__in=user_teams)

    practiced_dept_ids = set(
        Department.objects.filter(
            Q(athletes__in=active_profiles) | Q(players__in=active_profiles)
        ).values_list('id', flat=True)
    )
    practiced_dept_ids.update(t.department_id for t in user_teams if t.department_id)
    practiced_dept_ids.update(
        d_id for d_id in CategoryPlayer.objects.filter(cp_base_q)
        .values_list('category__tournament__department_id', flat=True)
        if d_id
    )
    for row in all_user_matches_qs.values_list('department_id', 'tournament__department_id'):
        if row[0]:
            practiced_dept_ids.add(row[0])
        if row[1]:
            practiced_dept_ids.add(row[1])

    available_departments = list(
        Department.objects.filter(id__in=practiced_dept_ids, club_id__in=active_club_ids, is_active=True)
        .select_related('club')
        .order_by('club__name', 'name')
    )

    sport_id = request.GET.get('sport_id', '').strip()
    selected_department = None
    if sport_id:
        selected_department = next(
            (d for d in available_departments if str(d.id) == sport_id),
            None,
        )

    if selected_department:
        matches_qs = all_user_matches_qs.filter(
            Q(department=selected_department)
            | Q(tournament__department=selected_department)
            | Q(team_a__department=selected_department)
            | Q(team_b__department=selected_department)
        )
    else:
        matches_qs = all_user_matches_qs

    def get_match_department(m):
        if m.department_id:
            return m.department
        if m.tournament_id and m.tournament.department_id:
            return m.tournament.department
        if m.team_a_id and m.team_a.department_id:
            return m.team_a.department
        if m.team_b_id and m.team_b.department_id:
            return m.team_b.department
        return None

    def get_user_side(m):
        in_a = (
            (m.player_a_id in active_profile_ids)
            or (m.player_a2_id in active_profile_ids)
            or (m.team_a_id in user_team_ids)
        )
        in_b = (
            (m.player_b_id in active_profile_ids)
            or (m.player_b2_id in active_profile_ids)
            or (m.team_b_id in user_team_ids)
        )
        if in_a and not in_b:
            return 'A'
        if in_b and not in_a:
            return 'B'
        if in_a:
            return 'A'
        return None

    def is_direct_score_match(m):
        if m.tournament_id:
            return bool(m.tournament.is_direct_score)
        if m.is_friendly and m.friendly_scoring_system:
            return m.friendly_scoring_system == 'direct_score'
        return (m.score_a is not None or m.score_b is not None) and (m.sets_a is None and m.sets_b is None)

    def evaluate_match_outcome(m, side):
        # Returns: ('win' | 'draw' | 'loss', score_for, score_against, is_direct)
        direct = is_direct_score_match(m)
        if direct:
            sf = (m.score_a or 0) if side == 'A' else (m.score_b or 0)
            sa = (m.score_b or 0) if side == 'A' else (m.score_a or 0)
        else:
            sf = (m.sets_a or 0) if side == 'A' else (m.sets_b or 0)
            sa = (m.sets_b or 0) if side == 'A' else (m.sets_a or 0)

        won_by_player = m.winner_id in active_profile_ids
        won_by_team = bool(m.winner_team_id and m.winner_team_id in user_team_ids)
        if won_by_player or won_by_team:
            return 'win', sf, sa, direct

        if direct and m.winner_id is None and m.winner_team_id is None:
            if m.score_a is not None and m.score_b is not None and m.score_a == m.score_b:
                if m.penalties_a is not None and m.penalties_b is not None and m.penalties_a != m.penalties_b:
                    pen_for = m.penalties_a if side == 'A' else m.penalties_b
                    pen_ag = m.penalties_b if side == 'A' else m.penalties_a
                    return ('win' if pen_for > pen_ag else 'loss'), sf, sa, direct
                return 'draw', sf, sa, direct

        if m.winner_id is not None or m.winner_team_id is not None:
            return 'loss', sf, sa, direct

        if sf > sa:
            return 'win', sf, sa, direct
        if sf == sa and direct:
            return 'draw', sf, sa, direct
        return 'loss', sf, sa, direct

    def get_chrono_key(m):
        m_ord = 0
        if getattr(m, 'scheduled_datetime', None):
            m_ord = m.scheduled_datetime.toordinal()

        t_ord = 0
        if m.tournament and getattr(m.tournament, 'start_date', None):
            t_ord = m.tournament.start_date.toordinal()

        if not t_ord:
            t_ord = m_ord

        if not t_ord:
            t_ord = -(m.tournament_id or 0)

        r_num = getattr(m, 'round_number', 0) or 0
        return (t_ord, m_ord, r_num, m.id)

    completed_matches = list(matches_qs.filter(status='completed'))
    completed_matches.sort(key=get_chrono_key)

    total_matches = 0
    wins = 0
    draws = 0
    losses = 0
    friendly_count = 0
    tournament_match_count = 0

    # Esportes coletivos / placar direto
    direct_matches_count = 0
    goals_for = 0
    goals_against = 0

    # Esportes de sets (Tênis, Beach Tennis, Padel, Vôlei)
    set_matches_count = 0
    sets_won = 0
    sets_lost = 0
    games_won = 0
    games_lost = 0

    match_evals = []
    for m in completed_matches:
        side = get_user_side(m)
        if not side:
            continue
        outcome, sf, sa, direct = evaluate_match_outcome(m, side)
        total_matches += 1
        if outcome == 'win':
            wins += 1
        elif outcome == 'draw':
            draws += 1
        else:
            losses += 1

        if m.is_friendly:
            friendly_count += 1
        else:
            tournament_match_count += 1

        if direct:
            direct_matches_count += 1
            goals_for += sf
            goals_against += sa
        else:
            set_matches_count += 1
            sets_won += sf
            sets_lost += sa
            for idx in range(1, 6):
                va = getattr(m, f'set{idx}_a', None)
                vb = getattr(m, f'set{idx}_b', None)
                if va is not None and vb is not None:
                    games_won += va if side == 'A' else vb
                    games_lost += vb if side == 'A' else va

        match_evals.append((m, side, outcome, direct))

    if total_matches > 0:
        if draws > 0 or (selected_department and selected_department.effective_sport_type == 'collective'):
            win_rate = ((wins * 3 + draws) / (total_matches * 3)) * 100
        else:
            win_rate = (wins / total_matches) * 100
    else:
        win_rate = 0

    # Súmula individual (MatchGoalScorer) nos jogos filtrados
    completed_ids = [m.id for m, _, _, _ in match_evals]
    scout_agg = MatchGoalScorer.objects.filter(
        player__in=active_profiles,
        match_id__in=completed_ids,
    ).aggregate(
        total_goals=Sum('goals_or_points'),
        total_assists=Sum('assists'),
        total_yellow=Sum('yellow_cards'),
        total_red=Sum('red_cards'),
    )
    scout_goals = scout_agg['total_goals'] or 0
    scout_assists = scout_agg['total_assists'] or 0
    scout_yellow = scout_agg['total_yellow'] or 0
    scout_red = scout_agg['total_red'] or 0
    has_scout_events = any([scout_goals, scout_assists, scout_yellow, scout_red])

    # Resumo por esporte (sempre calculado sobre all_user_matches_qs no clube selecionado)
    sport_breakdown = []
    if not selected_department and available_departments:
        all_completed = list(all_user_matches_qs.filter(status='completed'))
        by_dept = {}
        for d in available_departments:
            by_dept[d.id] = {
                'department': d,
                'matches': 0,
                'wins': 0,
                'draws': 0,
                'losses': 0,
                'is_collective': d.effective_sport_type == 'collective',
            }
        for m in all_completed:
            side = get_user_side(m)
            if not side:
                continue
            dept = get_match_department(m)
            if not dept or dept.id not in by_dept:
                continue
            outcome, _, _, _ = evaluate_match_outcome(m, side)
            entry = by_dept[dept.id]
            entry['matches'] += 1
            if outcome == 'win':
                entry['wins'] += 1
            elif outcome == 'draw':
                entry['draws'] += 1
            else:
                entry['losses'] += 1
        for entry in by_dept.values():
            if entry['matches'] > 0:
                if entry['draws'] > 0 or entry['is_collective']:
                    entry['rate'] = round(((entry['wins'] * 3 + entry['draws']) / (entry['matches'] * 3)) * 100, 1)
                else:
                    entry['rate'] = round((entry['wins'] / entry['matches']) * 100, 1)
                sport_breakdown.append(entry)

    # Últimos 15 jogos para o gráfico
    last_15 = match_evals[-15:]
    while len(last_15) < 15:
        last_15.append(None)

    chart_labels = []
    chart_data = []
    chart_details = []
    for idx, item in enumerate(last_15):
        chart_labels.append(f"J{idx+1}")
        if item is None:
            chart_data.append(None)
            chart_details.append({
                'opponent': '-',
                'tournament': '-',
                'result': 'Sem dados',
                'club': '-',
                'sport': '-',
                'score': '-',
            })
            continue

        m, side, outcome, _ = item
        if outcome == 'win':
            chart_data.append(1)
            result_text = "Vitória"
        elif outcome == 'draw':
            chart_data.append(0)
            result_text = "Empate"
        else:
            chart_data.append(-1)
            result_text = "Derrota"

        opponent_name = m.participant_b_name if side == 'A' else m.participant_a_name
        tournament_name = m.tournament.name if m.tournament else "Amistoso"
        m_club = m.effective_club
        club_name = m_club.name if m_club else "-"
        m_dept = get_match_department(m)
        sport_name = m_dept.name if m_dept else "-"
        score_text = m.score_display or "-"

        chart_details.append({
            'opponent': opponent_name or "Desconhecido",
            'tournament': tournament_name,
            'result': result_text,
            'club': club_name,
            'sport': sport_name,
            'score': score_text,
        })

    # Competições Ativas e Finalizadas (Individuais + Duplas + Equipes)
    cp_q = (
        Q(player__in=active_profiles)
        | Q(partner__in=active_profiles)
        | Q(roster__in=active_profiles)
    )
    if user_teams:
        cp_q |= Q(team__in=user_teams)

    cat_players = (
        CategoryPlayer.objects.filter(cp_q)
        .select_related('category', 'category__tournament', 'category__tournament__department', 'team', 'player')
        .distinct()
    )
    if selected_department:
        cat_players = cat_players.filter(category__tournament__department=selected_department)

    active_tournaments = list(cat_players.filter(category__tournament__is_finished=False).order_by('-id'))
    for cp in active_tournaments:
        if cp.category.tournament.tournament_type == 'ranking':
            cp.current_rank = CategoryPlayer.objects.filter(category=cp.category).filter(
                Q(points__gt=cp.points)
                | (Q(points=cp.points) & Q(wins__gt=cp.wins))
            ).count() + 1
        else:
            cp.current_rank = None

    finished_tournaments = list(cat_players.filter(category__tournament__is_finished=True).order_by('-category__tournament__id'))
    finished_data = []
    titles = 0
    for cp in finished_tournaments:
        t = cp.category.tournament
        phase = ""
        is_champion = False

        if t.tournament_type == 'ranking':
            rank = CategoryPlayer.objects.filter(category=cp.category).filter(
                Q(points__gt=cp.points)
                | (Q(points=cp.points) & Q(wins__gt=cp.wins))
            ).count() + 1
            phase = f"{rank}º Lugar"
            if rank == 1:
                is_champion = True
                titles += 1
        else:
            last_match = (
                Match.objects.filter(tournament=t, category=cp.category, status='completed')
                .filter(match_q)
                .order_by('round_number')
                .first()
            )
            if last_match:
                r = last_match.round_number
                won_last = (
                    last_match.winner_id in active_profile_ids
                    or (last_match.winner_team_id and last_match.winner_team_id in user_team_ids)
                )
                if r == 1:
                    phase = "Campeão" if won_last else "Vice-Campeão"
                    if won_last:
                        is_champion = True
                        titles += 1
                elif r == 2:
                    phase = "Semifinal"
                elif r == 3:
                    phase = "Quartas de Final"
                elif r == 4:
                    phase = "Oitavas de Final"
                else:
                    phase = f"Fase de 1/{2**(r-1)}"
            else:
                phase = "Não jogou"

        finished_data.append({
            'tournament': t,
            'category': cp.category,
            'team': cp.team,
            'phase': phase,
            'is_champion': is_champion,
        })

    recurring_dict = {}
    for cp in finished_tournaments:
        t = cp.category.tournament
        base_name = re.sub(r'\s*\d{4}\s*', '', t.name).strip()
        year_match = re.search(r'\d{4}', t.name)
        year = year_match.group(0) if year_match else "Geral"

        phase = next((d['phase'] for d in finished_data if d['tournament'] == t), "")

        if base_name not in recurring_dict:
            recurring_dict[base_name] = []
        recurring_dict[base_name].append({'year': year, 'phase': phase, 't_name': t.name})

    recurring_comparison = {k: v for k, v in recurring_dict.items() if len(v) > 1}

    is_collective_selected = bool(selected_department and selected_department.effective_sport_type == 'collective')
    show_draws = draws > 0 or is_collective_selected or direct_matches_count > 0
    show_collective_stats = direct_matches_count > 0 or has_scout_events or is_collective_selected
    show_set_stats = set_matches_count > 0 or (selected_department is not None and not is_collective_selected)

    context = {
        'my_profiles': all_profiles,
        'active_profile': active_profile,
        'available_departments': available_departments,
        'selected_department': selected_department,
        'multi_club_view': multi_club_view,
        'total_matches': total_matches,
        'tournament_match_count': tournament_match_count,
        'friendly_count': friendly_count,
        'wins': wins,
        'draws': draws,
        'losses': losses,
        'show_draws': show_draws,
        'win_rate': round(win_rate, 1),
        'titles': titles,
        'show_collective_stats': show_collective_stats,
        'direct_matches_count': direct_matches_count,
        'goals_for': goals_for,
        'goals_against': goals_against,
        'goal_diff': goals_for - goals_against,
        'scout_goals': scout_goals,
        'scout_assists': scout_assists,
        'scout_yellow': scout_yellow,
        'scout_red': scout_red,
        'show_set_stats': show_set_stats,
        'set_matches_count': set_matches_count,
        'sets_won': sets_won,
        'sets_lost': sets_lost,
        'sets_diff': sets_won - sets_lost,
        'games_won': games_won,
        'games_lost': games_lost,
        'games_diff': games_won - games_lost,
        'sport_breakdown': sport_breakdown,
        'chart_labels': json.dumps(chart_labels),
        'chart_data': json.dumps(chart_data),
        'chart_details': json.dumps(chart_details),
        'active_tournaments': active_tournaments,
        'finished_data': finished_data,
        'recurring_comparison': recurring_comparison,
    }
    return render(request, 'athlete_stats.html', context)


def manifest_json(request):
    manifest_path = os.path.join(settings.BASE_DIR, 'static', 'manifest.json')
    try:
        with open(manifest_path, 'r', encoding='utf-8') as f:
            content = f.read()
    except Exception:
        content = json.dumps({
            "name": "AllCourts365",
            "short_name": "AllCourts365",
            "start_url": "/pwa/start/",
            "id": "/pwa/start/",
            "scope": "/",
            "display": "standalone",
            "handle_links": "preferred",
            "launch_handler": {
                "client_mode": "auto"
            },
            "background_color": "#0f172a",
            "theme_color": "#0f172a",
            "related_applications": [
                {
                    "platform": "webapp",
                    "url": "/manifest.json"
                }
            ],
            "icons": [
                {
                    "src": "/static/icons/icon-192x192.png",
                    "sizes": "192x192",
                    "type": "image/png",
                    "purpose": "any"
                },
                {
                    "src": "/static/icons/icon-512x512.png",
                    "sizes": "512x512",
                    "type": "image/png",
                    "purpose": "any"
                }
            ]
        })
    return HttpResponse(content, content_type='application/manifest+json')


def service_worker_js(request):
    sw_path = os.path.join(settings.BASE_DIR, 'static', 'sw.js')
    try:
        with open(sw_path, 'r', encoding='utf-8') as f:
            content = f.read()
    except Exception:
        content = "self.addEventListener('fetch', () => {});"
    response = HttpResponse(content, content_type='application/javascript')
    response['Service-Worker-Allowed'] = '/'
    return response


def pwa_start(request):
    """
    Ponto de entrada do PWA instalado.
    Se o usuário já estiver logado, redireciona para a tela correta (painel do atleta, clube ou admin).
    Se deslogado, vai para a tela de login mantendo o next=/pwa/start/.
    """
    if request.user.is_authenticated:
        return redirect('login_redirect')
    return redirect(f"{reverse('account_login')}?next=/pwa/start/")


def pwa_offline(request):
    """Renderiza a página de aviso offline amigável quando o usuário perde a conexão."""
    return render(request, 'offline.html')


def pwa_install_guide(request):
    """Página de guia /instalar compartilhável com detecção automática de dispositivo."""
    return render(request, 'instalar.html')

