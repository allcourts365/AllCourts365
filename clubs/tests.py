from datetime import timedelta
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from django.contrib.auth.models import User

from .models import (
    Club, Department, Court, Player, Team, TeamMember,
    Tournament, Category, CategoryPlayer, Match, MatchGoalScorer
)
from .services import generate_team_knockout_bracket, generate_team_round_robin


class CollectiveSportsArchitectureTests(TestCase):
    def setUp(self):
        self.client = Client(HTTP_HOST='localhost')
        self.admin_user = User.objects.create_superuser('adm_test', 'adm@test.com', 'pass1234')
        self.admin_user.profile.terms_accepted = True
        self.admin_user.profile.save()
        self.club = Club.objects.create(
            name='Arena Teste',
            allow_visitors=True,
            allow_friendly_matches=True,
            allow_friendly_scheduling=True,
            allow_friendly_results=True,
        )
        self.dept = Department.objects.create(
            club=self.club,
            name='Futebol Society',
            sport_type='collective',
            is_active=True,
        )
        self.court = Court.objects.create(
            club=self.club,
            name='Campo 1',
            is_ranking_court=True,
            is_knockout_court=True,
            is_friendly_court=True,
        )

        # Cria 4 equipes com 6 atletas cada (capitão + 5 atletas)
        self.teams = []
        self.captain_users = []
        self.member_users = []
        for idx in range(1, 5):
            cap_user = User.objects.create_user(f'cap{idx}', f'cap{idx}@test.com', 'pass1234')
            cap_user.profile.terms_accepted = True
            cap_user.profile.save()
            cap_player = Player.objects.create(club=self.club, department=self.dept, user=cap_user, name=f'Capitão {idx}')
            team = Team.objects.create(club=self.club, department=self.dept, name=f'Time {idx}', captain=cap_player)
            for m_idx in range(1, 6):
                mu = User.objects.create_user(f'jog{idx}_{m_idx}', f'jog{idx}_{m_idx}@test.com', 'pass1234')
                mu.profile.terms_accepted = True
                mu.profile.save()
                mp = Player.objects.create(club=self.club, department=self.dept, user=mu, name=f'Jogador {idx}-{m_idx}')
                TeamMember.objects.create(team=team, player=mp, role='player', jersey_number=m_idx + 1)
                if idx == 1 and m_idx == 1:
                    self.member_users.append(mu)
            self.teams.append(team)
            self.captain_users.append(cap_user)

    def test_tennis_individual_regression(self):
        """Torneios individuais de tênis continuam calculando sets, vencedor e pontos sem regressão."""
        p1 = Player.objects.create(club=self.club, name='Tenista A')
        p2 = Player.objects.create(club=self.club, name='Tenista B')
        t = Tournament.objects.create(
            club=self.club,
            name='Ranking Tênis',
            tournament_type='ranking',
            competition_type=['simples'],
            scoring_system='sets_games',
            set_format='3_normal',
        )
        cat = Category.objects.create(tournament=t, name='Categoria A')
        cp1 = CategoryPlayer.objects.create(category=cat, player=p1)
        cp2 = CategoryPlayer.objects.create(category=cat, player=p2)
        m = Match.objects.create(
            tournament=t, category=cat, round_number=1,
            player_a=p1, player_b=p2,
            set1_a=6, set1_b=3, set2_a=6, set2_b=4
        )
        m.refresh_from_db()
        self.assertEqual(m.status, 'completed')
        self.assertEqual(m.winner, p1)
        self.assertEqual(m.sets_a, 2)
        self.assertEqual(m.sets_b, 0)
        cp1.refresh_from_db()
        cp2.refresh_from_db()
        self.assertEqual(cp1.points, 3)
        self.assertEqual(cp1.wins, 1)
        self.assertEqual(cp2.losses, 1)

    def test_knockout_collective_adm_only_and_penalties_advance(self):
        """
        Torneio Eliminatório coletivo:
        - Por padrão, apenas ADM controla agendamento/resultados (flags False).
        - Placar direto empatado com pênaltis (2x2, 4-3 pên.) avança vencedor para a Final.
        """
        t = Tournament.objects.create(
            club=self.club,
            department=self.dept,
            name='Copa Society 2026',
            tournament_type='knockout',
            competition_type=['equipes'],
            scoring_system='direct_score',
        )
        self.assertFalse(t.allow_player_scheduling)
        self.assertFalse(t.allow_player_results)

        cat = Category.objects.create(tournament=t, name='Livre')
        for team in self.teams:
            CategoryPlayer.objects.create(category=cat, team=team, payment_status='approved')

        ok, msg = generate_team_knockout_bracket(cat)
        self.assertTrue(ok, msg)

        semis = list(Match.objects.filter(category=cat, round_number=1).order_by('position_in_bracket'))
        final = Match.objects.get(category=cat, round_number=2)
        self.assertEqual(len(semis), 2)

        # Capitão NÃO pode agendar nem lançar resultado em torneio eliminatório
        self.assertFalse(semis[0].can_captains_schedule)
        self.assertFalse(semis[0].can_captains_report_result)

        cap_user = semis[0].team_a.captain.user
        self.client.force_login(cap_user)
        resp = self.client.post(
            reverse('clubs:team_match_result_action', args=[semis[0].id]),
            {'action': 'report_result', 'score_a': '3', 'score_b': '1'}
        )
        self.assertEqual(resp.status_code, 302)
        semis[0].refresh_from_db()
        self.assertEqual(semis[0].status, 'pending')

        # ADM lança empate 2x2 com pênaltis 4x3 na Semifinal 1
        semis[0].score_a = 2
        semis[0].score_b = 2
        semis[0].extra_time = True
        semis[0].penalties_a = 4
        semis[0].penalties_b = 3
        semis[0].save()

        self.assertEqual(semis[0].status, 'completed')
        self.assertEqual(semis[0].winner_team, semis[0].team_a)

        # Semifinal 2: 3x1
        semis[1].score_a = 3
        semis[1].score_b = 1
        semis[1].save()

        final.refresh_from_db()
        self.assertEqual(final.team_a, semis[0].team_a)
        self.assertEqual(final.team_b, semis[1].team_a)

        # Bracket renderiza com sucesso (HTTP 200)
        resp_page = self.client.get(reverse('clubs:knockout_bracket', args=[self.club.id, t.id, cat.id]))
        self.assertEqual(resp_page.status_code, 200)
        html = resp_page.content.decode('utf-8')
        self.assertIn(semis[0].team_a.name, html)
        self.assertIn('(4)', html)

        # Caso o ADM queira liberar especificamente em UM torneio eliminatório, a config por torneio persiste
        t.allow_player_scheduling = True
        t.allow_player_results = True
        t.save()
        t.refresh_from_db()
        self.assertTrue(t.allow_player_scheduling)
        self.assertTrue(t.allow_player_results)

    def test_seasonal_collective_captain_permissions_and_standings(self):
        """
        Torneio Sazonal Coletivo:
        - Segue as flags allow_player_scheduling / allow_player_results do ADM.
        - Apenas capitães podem propor/aceitar horários e lançar/aprovar placares.
        - Tabela atualiza J, V, E, D, GP, GC, SG, PTS.
        """
        t = Tournament.objects.create(
            club=self.club,
            department=self.dept,
            name='Liga Society 2026',
            tournament_type='ranking',
            competition_type=['equipes'],
            scoring_system='direct_score',
            allow_player_scheduling=True,
            allow_player_results=True,
            points_team_win=3,
            points_team_draw=1,
            points_team_loss=0,
        )
        cat = Category.objects.create(tournament=t, name='Série A')
        for team in self.teams:
            CategoryPlayer.objects.create(category=cat, team=team, payment_status='approved')

        ok, _ = generate_team_round_robin(cat)
        self.assertTrue(ok)
        self.assertEqual(Match.objects.filter(category=cat).count(), 6)

        m = Match.objects.filter(category=cat, team_a=self.teams[0]).first()
        cap_a = m.team_a.captain.user
        cap_b = m.team_b.captain.user

        # Membro comum (não capitão) do Time 1 NÃO pode lançar placar
        self.client.force_login(self.member_users[0])
        self.client.post(
            reverse('clubs:team_match_result_action', args=[m.id]),
            {'action': 'report_result', 'score_a': '5', 'score_b': '0'}
        )
        m.refresh_from_db()
        self.assertEqual(m.result_status, 'unreported')

        # Capitão A propõe horário e Capitão B aceita
        future_dt = timezone.localtime() + timedelta(days=2)
        self.client.force_login(cap_a)
        self.client.post(
            reverse('clubs:team_match_schedule_action', args=[m.id]),
            {
                'action': 'propose_schedule',
                'date': future_dt.strftime('%Y-%m-%d'),
                'time': '19:00',
                'court_id': str(self.court.id),
            }
        )
        m.refresh_from_db()
        self.assertEqual(m.schedule_status, 'aguardando_adversario')

        self.client.force_login(cap_b)
        self.client.post(
            reverse('clubs:team_match_schedule_action', args=[m.id]),
            {'action': 'accept_schedule'}
        )
        m.refresh_from_db()
        self.assertEqual(m.schedule_status, 'agendado')

        # Capitão A lança placar 4x2 -> pendente -> Capitão B aprova
        self.client.force_login(cap_a)
        self.client.post(
            reverse('clubs:team_match_result_action', args=[m.id]),
            {'action': 'report_result', 'score_a': '4', 'score_b': '2'}
        )
        m.refresh_from_db()
        self.assertEqual(m.result_status, 'pending_approval')

        self.client.force_login(cap_b)
        self.client.post(
            reverse('clubs:team_match_result_action', args=[m.id]),
            {'action': 'approve_result'}
        )
        m.refresh_from_db()
        self.assertEqual(m.status, 'completed')
        self.assertEqual(m.winner_team, m.team_a)

        cp_a = CategoryPlayer.objects.get(category=cat, team=m.team_a)
        cp_b = CategoryPlayer.objects.get(category=cat, team=m.team_b)
        self.assertEqual((cp_a.points, cp_a.wins, cp_a.goals_for, cp_a.goals_against, cp_a.goal_difference), (3, 1, 4, 2, 2))
        self.assertEqual((cp_b.points, cp_b.losses, cp_b.goals_for, cp_b.goals_against, cp_b.goal_difference), (0, 1, 2, 4, -2))

        # Quando ADM desliga flags, capitães são bloqueados
        t.allow_player_scheduling = False
        t.allow_player_results = False
        t.save()
        m2 = Match.objects.filter(category=cat, status='pending').first()
        self.assertFalse(m2.can_captains_schedule)
        self.assertFalse(m2.can_captains_report_result)

        # Página do ranking renderiza tabela coletiva
        resp = self.client.get(reverse('clubs:ranking_detail', args=[self.club.id, t.id]))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        self.assertIn('GP', html)
        self.assertIn('SG', html)

    def test_friendly_matches_full_flow_and_permissions(self):
        """Seção de Amistosos: convite, aceite, agendamento, placar com empate e bloqueio por flag."""
        cap1 = self.captain_users[0]
        cap2 = self.captain_users[1]
        team1 = self.teams[0]
        team2 = self.teams[1]

        # Capitão 1 convida Time 2
        self.client.force_login(cap1)
        resp = self.client.post(reverse('clubs:friendly_matches'), {
            'action': 'create_friendly',
            'team_a_id': str(team1.id),
            'team_b_id': str(team2.id),
            'scoring_system': 'direct_score',
        })
        self.assertEqual(resp.status_code, 302)
        friendly = Match.objects.get(is_friendly=True, team_a=team1, team_b=team2)
        self.assertEqual(friendly.friendly_status, 'pending_invite')

        # Capitão 2 aceita convite
        self.client.force_login(cap2)
        self.client.post(reverse('clubs:friendly_matches'), {
            'action': 'accept_friendly',
            'match_id': str(friendly.id),
        })
        friendly.refresh_from_db()
        self.assertEqual(friendly.friendly_status, 'accepted')

        # Capitão 1 propõe horário e Capitão 2 confirma
        future_dt = timezone.localtime() + timedelta(days=1)
        self.client.force_login(cap1)
        self.client.post(reverse('clubs:team_match_schedule_action', args=[friendly.id]), {
            'action': 'propose_schedule',
            'date': future_dt.strftime('%Y-%m-%d'),
            'time': '20:00',
            'court_id': str(self.court.id),
        })
        self.client.force_login(cap2)
        self.client.post(reverse('clubs:team_match_schedule_action', args=[friendly.id]), {
            'action': 'accept_schedule',
        })
        friendly.refresh_from_db()
        self.assertEqual(friendly.schedule_status, 'agendado')

        # Aparece na agenda pública de quadras do clube
        resp_agenda = self.client.get(f"{reverse('clubs:public_schedule', args=[self.club.id])}?data={future_dt.strftime('%Y-%m-%d')}")
        self.assertEqual(resp_agenda.status_code, 200)
        self.assertIn(team1.name, resp_agenda.content.decode('utf-8'))

        # Capitão 1 lança empate 3x3 e Capitão 2 aprova
        self.client.force_login(cap1)
        self.client.post(reverse('clubs:team_match_result_action', args=[friendly.id]), {
            'action': 'report_result',
            'score_a': '3',
            'score_b': '3',
        })
        self.client.force_login(cap2)
        self.client.post(reverse('clubs:team_match_result_action', args=[friendly.id]), {
            'action': 'approve_result',
        })
        friendly.refresh_from_db()
        self.assertEqual(friendly.status, 'completed')
        self.assertIsNone(friendly.winner_team)
        self.assertEqual(friendly.score_display, '3 x 3')

        # Se o clube desabilita agendamento em amistosos, bloqueia capitães
        self.club.allow_friendly_scheduling = False
        self.club.save()
        friendly.refresh_from_db()
        self.assertFalse(friendly.can_captains_schedule)

        # Páginas de Meus Times, Equipe, Amistosos e Calendário carregam 200
        self.assertEqual(self.client.get(reverse('clubs:my_teams')).status_code, 200)
        self.assertEqual(self.client.get(reverse('clubs:team_detail', args=[self.club.id, team1.id])).status_code, 200)
        self.assertEqual(self.client.get(reverse('clubs:friendly_matches')).status_code, 200)
        self.assertEqual(self.client.get(reverse('athlete_calendar')).status_code, 200)

    def test_unified_spreadsheet_import_teams_reuse_create_and_history(self):
        """
        Planilha unificada com abas (Individuais / Equipes):
        - Reaproveita equipe existente pelo nome (case-insensitive), mesmo sem relistar atletas.
        - Adiciona novo atleta sem perder elenco existente em equipe já cadastrada.
        - Cria nova equipe definindo o capitão marcado como 'Sim'.
        - Ignora equipe nova sem atletas com aviso claro.
        - Importa histórico coletivo e recalcula pontos/gols.
        """
        import io
        import openpyxl
        from .services import import_teams_from_workbook, import_team_history_from_workbook, pick_workbook_sheet

        wb = openpyxl.load_workbook('static/planilha_torneio.xlsx')
        self.assertIn('Individuais', wb.sheetnames)
        self.assertIn('Equipes', wb.sheetnames)

        # Mesmo com a aba 'Equipes' ativa, torneio individual escolhe 'Individuais'
        wb.active = wb.sheetnames.index('Equipes')
        self.assertEqual(pick_workbook_sheet(wb, is_team_based=False).title, 'Individuais')
        self.assertEqual(pick_workbook_sheet(wb, is_team_based=True).title, 'Equipes')

        ws = wb['Equipes']
        # 1. Equipe existente (lowercase, sem listar atletas -> usa elenco atual!)
        ws.append(['time 1', 'Série Ouro', '', '', '', '', '', 'x'])
        # 2. Equipe existente com 1 reforço novo
        ws.append(['Time 2', 'Série Ouro', 'Reforço 99', 'Não', 99, '', 'Não', ''])
        # 3. Equipe nova com 2 atletas, 2º marcado como Capitão
        ws.append(['Galácticos FC', 'Série Ouro', 'Atleta Novo 1', 'Não', 7, '', 'Não', ''])
        ws.append(['Galácticos FC', 'Série Ouro', 'Capitão Galáctico', 'Sim', 10, '', 'Não', ''])
        # 4. Equipe nova sem nenhum atleta -> agora é criada normalmente sem capitão e inscrita na categoria
        ws.append(['Time Fantasma', 'Série Ouro', '', '', '', '', '', ''])

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)

        t_sazonal = Tournament.objects.create(
            club=self.club,
            department=self.dept,
            name='Campeonato Society Planilha',
            tournament_type='ranking',
            competition_type=['equipes'],
            scoring_system='direct_score',
        )

        ok, summary, warns = import_teams_from_workbook(None, t_sazonal, buf, mode='ranking')
        self.assertTrue(ok, summary)
        self.assertIn('2 reaproveitada(s)', summary)
        self.assertIn('2 criada(s)', summary)

        # Equipe 1 reaproveitada sem duplicar e mantendo 6 atletas
        self.assertEqual(Team.objects.filter(club=self.club, name__iexact='Time 1').count(), 1)
        self.assertEqual(self.teams[0].team_memberships.count(), 6)

        # Equipe 2 reaproveitada com 6 antigos + 1 reforço = 7 atletas
        self.assertEqual(self.teams[1].team_memberships.count(), 7)
        self.assertTrue(TeamMember.objects.filter(team=self.teams[1], player__name='Reforço 99', jersey_number=99).exists())

        # Galácticos FC criado com capitão correto
        gal = Team.objects.get(club=self.club, name='Galácticos FC')
        self.assertEqual(gal.captain.name, 'Capitão Galáctico')
        self.assertEqual(gal.team_memberships.count(), 2)
        # Time Fantasma criado mesmo sem atletas (captain=None)
        fantasma = Team.objects.get(club=self.club, name='Time Fantasma')
        self.assertIsNone(fantasma.captain)

        # Rodadas geradas para 4 equipes (6 jogos)
        cat = Category.objects.get(tournament=t_sazonal, name='Série Ouro')
        self.assertEqual(Match.objects.filter(category=cat).count(), 6)

        # Testa também a planilha unificada de histórico na aba Equipes
        wb_hist = openpyxl.load_workbook('static/planilha_historico.xlsx')
        ws_h = wb_hist['Equipes']
        ws_h.append(['Time 1', 'Galácticos FC', 3, 1, '', '', 'Série Ouro', 1, 'Finalizado'])
        ws_h.append(['Time 2', 'Galácticos FC', 2, 2, '', '', 'Série Ouro', 2, 'Finalizado'])
        buf_h = io.BytesIO()
        wb_hist.save(buf_h)
        buf_h.seek(0)

        ok_h, msg_h, warns_h = import_team_history_from_workbook(None, t_sazonal, buf_h)
        self.assertTrue(ok_h, msg_h)
        self.assertEqual(warns_h, [])

        cp_t1 = CategoryPlayer.objects.get(category=cat, team=self.teams[0])
        cp_t2 = CategoryPlayer.objects.get(category=cat, team=self.teams[1])
        cp_gal = CategoryPlayer.objects.get(category=cat, team=gal)
        self.assertEqual((cp_t1.points, cp_t1.wins, cp_t1.goals_for, cp_t1.goals_against), (3, 1, 3, 1))
        self.assertEqual((cp_t2.points, cp_t2.draws, cp_t2.goals_for, cp_t2.goals_against), (1, 1, 2, 2))
        self.assertEqual((cp_gal.points, cp_gal.draws, cp_gal.losses, cp_gal.goals_for, cp_gal.goals_against), (1, 1, 1, 3, 5))

    def test_court_segregation_by_department(self):
        """Quadras de Tênis e Campos de Futebol ficam segregados por departamento na programação e nos amistosos."""
        from datetime import date, time
        from .scheduling import generate_knockout_schedule

        self.club.weekday_open = time(8, 0)
        self.club.weekday_close = time(22, 0)
        self.club.saturday_open = time(8, 0)
        self.club.saturday_close = time(22, 0)
        self.club.sunday_open = time(8, 0)
        self.club.sunday_close = time(22, 0)
        self.club.save()

        dept_tenis = Department.objects.create(
            club=self.club,
            name='Tênis',
            sport_type='individual',
            is_active=True,
        )
        # self.court ('Campo 1') passa a ser do departamento Futebol
        self.court.department = self.dept
        self.court.save()

        quadra_tenis_1 = Court.objects.create(
            club=self.club,
            department=dept_tenis,
            name='Quadra Saibro 1',
            is_ranking_court=True,
            is_knockout_court=True,
            is_friendly_court=True,
        )
        quadra_geral = Court.objects.create(
            club=self.club,
            department=None,
            name='Quadra Legada Sem Depto',
            is_ranking_court=True,
            is_knockout_court=True,
            is_friendly_court=True,
        )

        # Torneio eliminatório de Futebol deve usar SOMENTE Campo 1
        t_fut = Tournament.objects.create(
            club=self.club,
            department=self.dept,
            name='Copa Futebol Segregada',
            tournament_type='knockout',
            competition_type=['equipes'],
            scoring_system='direct_score',
            start_date=date(2026, 12, 12),
            end_date=date(2026, 12, 13),
            match_duration=90,
        )
        cat = Category.objects.create(tournament=t_fut, name='A')
        for team in self.teams:
            CategoryPlayer.objects.create(category=cat, team=team, payment_status='approved')

        ok, msg = generate_team_knockout_bracket(cat)
        self.assertTrue(ok, msg)

        ok_s, msg_s = generate_knockout_schedule(t_fut.id)
        self.assertTrue(ok_s, msg_s)

        scheduled_matches = list(Match.objects.filter(tournament=t_fut).order_by('round_number', 'position_in_bracket'))
        self.assertEqual(len(scheduled_matches), 3)
        for m in scheduled_matches:
            self.assertEqual(m.court_id, self.court.id)
            self.assertNotEqual(m.court_id, quadra_tenis_1.id)
            self.assertNotEqual(m.court_id, quadra_geral.id)

        # Semifinais (round 1) terminam antes da Final (round 2)
        semis = [m for m in scheduled_matches if m.round_number == 1]
        final = [m for m in scheduled_matches if m.round_number == 2][0]
        for sm in semis:
            self.assertLessEqual(sm.scheduled_datetime + timedelta(minutes=90), final.scheduled_datetime)

        # Court.for_context para Tênis retorna apenas Quadra Saibro 1
        tenis_courts = list(Court.for_context(self.club, department=dept_tenis, is_knockout_court=True))
        self.assertEqual([c.id for c in tenis_courts], [quadra_tenis_1.id])

        # Capitão de Futebol tentando agendar amistoso em quadra de Tênis é bloqueado
        friendly = Match.objects.create(
            club=self.club,
            department=self.dept,
            is_friendly=True,
            friendly_status='accepted',
            team_a=self.teams[0],
            team_b=self.teams[1],
            status='pending',
        )
        self.client.force_login(self.captain_users[0])
        future_dt = timezone.localtime(timezone.now() + timedelta(days=3))
        self.client.post(
            reverse('clubs:team_match_schedule_action', args=[friendly.id]),
            {
                'action': 'propose_schedule',
                'date': future_dt.strftime('%Y-%m-%d'),
                'time': '18:00',
                'court_id': str(quadra_tenis_1.id),
            },
        )
        friendly.refresh_from_db()
        self.assertIsNone(friendly.proposed_court_id)

    def test_two_phase_validator_all_scenarios(self):
        """Valida todas as combinações de Grupos x Classificados x Repescagem no modelo e no RankingTournamentForm."""
        from .admin import RankingTournamentForm

        # 1. Grupo único -> Top 8 válido
        t_unico = Tournament(
            club=self.club, name='T1', tournament_type='ranking',
            season_format='duas_fases', use_groups=False, knockout_stage_size=8,
        )
        res = t_unico.validate_two_phase_config()
        self.assertTrue(res['valid'])
        self.assertEqual(res['direct_total'], 8)

        # 2. 4 grupos x 2 = 8 (exato)
        t_exact = Tournament(
            club=self.club, name='T2', tournament_type='ranking',
            season_format='duas_fases', use_groups=True, num_groups=4,
            qualifiers_per_group=2, knockout_stage_size=8,
        )
        res2 = t_exact.validate_two_phase_config()
        self.assertTrue(res2['valid'])
        self.assertEqual(res2['missing'], 0)

        # 3. 3 grupos x 2 = 6 para 8 SEM marcar repescagem -> pede 2 melhores 3ºs
        t_need_wc = Tournament(
            club=self.club, name='T3', tournament_type='ranking',
            season_format='duas_fases', use_groups=True, num_groups=3,
            qualifiers_per_group=2, knockout_stage_size=8, include_best_wildcards=False,
        )
        res3 = t_need_wc.validate_two_phase_config()
        self.assertFalse(res3['valid'])
        self.assertEqual(res3['status'], 'needs_wildcards')
        self.assertEqual(res3['missing'], 2)
        self.assertEqual(res3['next_rank'], 3)

        # 4. 3 grupos x 2 = 6 para 8 COM repescagem marcada -> válido com wildcard_count=2
        t_need_wc.include_best_wildcards = True
        res4 = t_need_wc.validate_two_phase_config()
        self.assertTrue(res4['valid'])
        self.assertEqual(res4['missing'], 2)

        # 5. 2 grupos x 2 = 4 para 8 -> impossível mesmo com todos os 3ºs (máx 2)
        t_impossible = Tournament(
            club=self.club, name='T5', tournament_type='ranking',
            season_format='duas_fases', use_groups=True, num_groups=2,
            qualifiers_per_group=2, knockout_stage_size=8, include_best_wildcards=True,
        )
        res5 = t_impossible.validate_two_phase_config()
        self.assertFalse(res5['valid'])
        self.assertEqual(res5['status'], 'error')

        # 6. 4 grupos x 3 = 12 para 8 -> excesso bloqueado
        t_excess = Tournament(
            club=self.club, name='T6', tournament_type='ranking',
            season_format='duas_fases', use_groups=True, num_groups=4,
            qualifiers_per_group=3, knockout_stage_size=8,
        )
        res6 = t_excess.validate_two_phase_config()
        self.assertFalse(res6['valid'])
        self.assertEqual(res6['status'], 'error')

        # 7. Formulário do Admin valida e preenche wildcard_count automaticamente
        base_form_data = {
            'club': self.club.id,
            'department': self.dept.id,
            'name': 'Liga Duas Fases Admin',
            'tournament_type': 'ranking',
            'competition_type': ['equipes'],
            'scoring_system': 'direct_score',
            'current_round': 1,
            'number_of_brackets': 1,
            'match_duration': 90,
            'season_format': 'duas_fases',
            'use_groups': True,
            'num_groups': 3,
            'group_stage_turns': 1,
            'knockout_stage_size': 8,
            'qualifiers_per_group': 2,
            'include_best_wildcards': False,
            'knockout_legs': 1,
            'knockout_final_single_leg': True,
        }
        f_invalid = RankingTournamentForm(data=base_form_data)
        self.assertFalse(f_invalid.is_valid())
        base_form_data['include_best_wildcards'] = True
        f_valid = RankingTournamentForm(data=base_form_data)
        self.assertTrue(f_valid.is_valid(), f_valid.errors)
        self.assertEqual(f_valid.cleaned_data['wildcard_count'], 2)

    def test_two_phase_groups_wildcards_returno_and_auto_knockout(self):
        """
        3 Grupos x 3 Equipes (9 equipes), Turno e Returno (18 jogos na 1ª fase),
        Top 2 por grupo + 2 melhores 3º colocados = 8 no Mata-Mata.
        Ao finalizar o 18º jogo, a 2ª fase (Quartas -> Semis -> Final) é gerada automaticamente.
        """
        from .services import generate_two_phase_group_stage, rank_group_standings

        # Cria mais 5 equipes para totalizar 9 equipes (self.teams já tem 4)
        extra_teams = list(self.teams)
        for idx in range(5, 10):
            cu = User.objects.create_user(f'cap_extra_{idx}', f'cap_extra_{idx}@test.com', 'pass1234')
            cp_p = Player.objects.create(club=self.club, department=self.dept, user=cu, name=f'Capitão Extra {idx}')
            extra_teams.append(Team.objects.create(club=self.club, department=self.dept, name=f'Time {idx}', captain=cp_p))

        t = Tournament.objects.create(
            club=self.club,
            department=self.dept,
            name='Copa Sazonal Duas Fases',
            tournament_type='ranking',
            competition_type=['equipes'],
            scoring_system='direct_score',
            season_format='duas_fases',
            use_groups=True,
            num_groups=3,
            group_stage_turns=2,  # Turno e Returno
            knockout_stage_size=8,
            qualifiers_per_group=2,
            include_best_wildcards=True,
            knockout_legs=1,
            is_active=True,
        )
        self.assertEqual(t.wildcard_count, 2)

        cat = Category.objects.create(tournament=t, name='Série Ouro')
        # Fixa manualmente 3 equipes no Grupo A para testar preservação do Grupo manual
        for idx, tm in enumerate(extra_teams):
            CategoryPlayer.objects.create(
                category=cat,
                team=tm,
                payment_status='approved',
                is_seed=(idx < 3),
                group_name='A' if idx < 3 else None,
            )

        ok, msg = generate_two_phase_group_stage(cat, reset_existing=True)
        self.assertTrue(ok, msg)

        # 3 grupos com 3 times cada; turno e returno = 3*2 = 6 jogos por grupo -> 18 jogos
        self.assertEqual(CategoryPlayer.objects.filter(category=cat, group_name='A').count(), 3)
        self.assertEqual(CategoryPlayer.objects.filter(category=cat, group_name='B').count(), 3)
        self.assertEqual(CategoryPlayer.objects.filter(category=cat, group_name='C').count(), 3)
        group_matches = list(Match.objects.filter(category=cat, stage='group').order_by('round_number', 'id'))
        self.assertEqual(len(group_matches), 18)

        # Finaliza 17 de 18 jogos: 2ª fase NÃO pode ter sido gerada ainda
        for m in group_matches[:-1]:
            m.score_a = 2
            m.score_b = 1
            m.save()
        self.assertEqual(Match.objects.filter(category=cat, stage='knockout').count(), 0)

        # Finaliza o 18º e último jogo: gatilho automático cria Quartas (4) + Semis (2) + Final (1) = 7 jogos!
        last_m = group_matches[-1]
        last_m.score_a = 3
        last_m.score_b = 0
        last_m.save()

        ko_matches = list(Match.objects.filter(category=cat, stage='knockout').order_by('round_number', 'position_in_bracket'))
        self.assertEqual(len(ko_matches), 7)
        qfs = [m for m in ko_matches if m.round_number == 1]
        semis = [m for m in ko_matches if m.round_number == 2]
        final = [m for m in ko_matches if m.round_number == 3][0]
        self.assertEqual(len(qfs), 4)
        self.assertEqual(len(semis), 2)

        # Confirma que os 8 classificados são exatamente 6 diretos + 2 melhores 3ºs
        standings = rank_group_standings(cat)
        self.assertEqual(len(standings['qualifiers']), 8)
        self.assertEqual(len(standings['wildcards_table']), 3)
        self.assertEqual(sum(1 for w in standings['wildcards_table'] if w['status'] == 'wildcard'), 2)

        # Salva pontos da 1ª fase antes do mata-mata para garantir que mata-mata NÃO altera tabela da 1ª fase
        pts_before = dict(CategoryPlayer.objects.filter(category=cat).values_list('team_id', 'points'))

        # Joga as 4 Quartas (primeira decidida nos pênaltis!)
        qfs[0].score_a, qfs[0].score_b, qfs[0].penalties_a, qfs[0].penalties_b = 1, 1, 5, 4
        qfs[0].save()
        for qf in qfs[1:]:
            qf.score_a, qf.score_b = 2, 0
            qf.save()

        semis[0].refresh_from_db()
        semis[1].refresh_from_db()
        self.assertEqual(semis[0].team_a_id, qfs[0].team_a_id)
        self.assertEqual(semis[0].team_b_id, qfs[1].team_a_id)
        self.assertEqual(semis[1].team_a_id, qfs[2].team_a_id)
        self.assertEqual(semis[1].team_b_id, qfs[3].team_a_id)

        # Semis -> Final -> Campeão
        semis[0].score_a, semis[0].score_b = 2, 1
        semis[0].save()
        semis[1].score_a, semis[1].score_b = 0, 3
        semis[1].save()
        final.refresh_from_db()
        self.assertEqual(final.team_a_id, semis[0].team_a_id)
        self.assertEqual(final.team_b_id, semis[1].team_b_id)
        final.score_a, final.score_b = 4, 2
        final.save()

        # Pontos da 1ª fase permaneceram intactos!
        pts_after = dict(CategoryPlayer.objects.filter(category=cat).values_list('team_id', 'points'))
        self.assertEqual(pts_before, pts_after)

        # Página pública do torneio renderiza Grupos, Repescagem e Mata-Mata sem erros
        resp = self.client.get(reverse('clubs:ranking_detail', args=[self.club.id, t.id]))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        self.assertIn('2ª Fase (Mata-Mata)', html)
        self.assertIn('Grupo A', html)
        self.assertIn('Repescagem', html)
        self.assertIn(final.team_a.name, html)

    def test_two_phase_knockout_two_legs_aggregate_and_penalties(self):
        """Testa 2ª Fase em Ida e Volta com placar agregado e pênaltis + Final em Jogo Único."""
        from .services import generate_two_phase_group_stage

        t = Tournament.objects.create(
            club=self.club,
            department=self.dept,
            name='Copa Ida e Volta',
            tournament_type='ranking',
            competition_type=['equipes'],
            scoring_system='direct_score',
            season_format='duas_fases',
            use_groups=False,
            group_stage_turns=1,
            knockout_stage_size=4,
            knockout_legs=2,
            knockout_final_single_leg=True,
            is_active=True,
        )
        cat = Category.objects.create(tournament=t, name='A')
        for tm in self.teams:
            CategoryPlayer.objects.create(category=cat, team=tm, payment_status='approved')

        ok, msg = generate_two_phase_group_stage(cat, reset_existing=True)
        self.assertTrue(ok, msg)

        # Finaliza todos os 6 jogos da 1ª fase (4 times todos-contra-todos)
        for m in Match.objects.filter(category=cat, stage='group'):
            m.score_a, m.score_b = 2, 1
            m.save()

        # Deve ter criado 2 Semifinais Ida+Volta (4 jogos) + 1 Final jogo único = 5 jogos
        ko_all = Match.objects.filter(category=cat, stage='knockout')
        self.assertEqual(ko_all.count(), 5)

        s1_ida = ko_all.get(round_number=1, position_in_bracket=1, leg=1)
        s1_volta = ko_all.get(round_number=1, position_in_bracket=1, leg=2)
        s2_ida = ko_all.get(round_number=1, position_in_bracket=2, leg=1)
        s2_volta = ko_all.get(round_number=1, position_in_bracket=2, leg=2)
        final = ko_all.get(round_number=2)
        self.assertIsNone(final.leg)

        # Semi 1: vencedor por agregado (Ida: B ganha 2x0 fora; Volta: B perde 1x2 em casa -> agregado B 3x2)
        seed_b = s1_ida.team_b  # melhor campanha (mandante na Volta)
        s1_ida.score_a, s1_ida.score_b = 0, 2
        s1_ida.save()
        final.refresh_from_db()
        self.assertIsNone(final.team_a_id)  # Ainda não avançou só com a Ida!

        s1_volta.score_a, s1_volta.score_b = 1, 2  # seed_b é team_a na Volta -> total seed_b = 2+1=3, adv = 0+2=2
        s1_volta.save()
        final.refresh_from_db()
        self.assertEqual(final.team_a_id, seed_b.id)

        # Semi 2: empate no agregado (1x0 Ida, 1x0 Volta -> 1x1 agregado), decidido nos pênaltis da Volta (5x4 para team_a da Volta)
        s2_ida.score_a, s2_ida.score_b = 1, 0
        s2_ida.save()
        s2_volta.score_a, s2_volta.score_b = 1, 0
        s2_volta.penalties_a, s2_volta.penalties_b = 5, 4
        s2_volta.save()
        final.refresh_from_db()
        self.assertEqual(final.team_b_id, s2_volta.team_a_id)

    def test_simples_and_duplas_same_tournament_excel_schedule_and_ui(self):
        """
        Mesmo torneio com Simples + Duplas (Duplas usando o modelo unificado Team com team_type='dupla'):
        - Reaproveita dupla já existente pelo nome ('Dupla Falta') mesmo sem listar atletas!
        - Cria dupla nova COM atletas e capitão ('Os Sem Saque').
        - Cria dupla nova SEM atletas ('Dupla Nova Sem Elenco', captain=None) para preencher depois!
        - Cria Categoria 'A' em Simples e Categoria 'A' em Duplas sem colisão.
        - Programação automática expande membros das duplas e NUNCA agenda Pedro em Simples e Duplas no mesmo horário.
        - Vitória por sets (6-3, 6-4) na semifinal de Duplas avança a dupla (winner_team) para a Final.
        - Calendário exibe a partida da 'Dupla Falta' para o parceiro não-capitão (Pedro) e o site agrupa por Modalidade.
        """
        import io
        import json
        import openpyxl
        from datetime import date, time
        from django.contrib.admin.sites import AdminSite
        from django.contrib.messages.storage.fallback import FallbackStorage
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import RequestFactory
        from .admin import KnockoutTournamentAdmin
        from .models import KnockoutTournament
        from .scheduling import generate_knockout_schedule

        self.club.weekday_open = time(8, 0)
        self.club.weekday_close = time(22, 0)
        self.club.saturday_open = time(8, 0)
        self.club.saturday_close = time(22, 0)
        self.club.sunday_open = time(8, 0)
        self.club.sunday_close = time(22, 0)
        self.club.save()

        Court.objects.create(
            club=self.club,
            name='Quadra 2',
            is_ranking_court=True,
            is_knockout_court=True,
            is_friendly_court=True,
        )

        # Cria dupla pré-existente 'Dupla Falta' com João (capitão) e Pedro (parceiro)
        u_pedro = User.objects.create_user('pedro_duplas', 'pedro_duplas@test.com', 'pass1234')
        u_pedro.profile.terms_accepted = True
        u_pedro.profile.save()
        p_joao = Player.objects.create(club=self.club, name='João Duplas')
        p_pedro = Player.objects.create(club=self.club, user=u_pedro, name='Pedro Duplas')
        dupla_falta = Team.objects.create(club=self.club, team_type='dupla', name='Dupla Falta', captain=p_joao)
        TeamMember.objects.create(team=dupla_falta, player=p_pedro, role='player')

        wb = openpyxl.load_workbook('static/planilha_torneio.xlsx')
        self.assertIn('Individuais', wb.sheetnames)
        self.assertIn('Duplas', wb.sheetnames)

        ws_ind = wb['Individuais']
        ws_ind.append(['João Duplas', 'A', '', 'Não', 'x', ''])
        ws_ind.append(['Pedro Duplas', 'A', '', 'Não', '', ''])
        ws_ind.append(['Carlos Simples', 'A', '', 'Não', '', ''])
        ws_ind.append(['Lucas Simples', 'A', '', 'Não', '', ''])

        ws_dup = wb['Duplas']
        # 1. Dupla existente sem atletas listados -> reaproveita cadastro e elenco!
        ws_dup.append(['dupla falta', 'A', '', '', '', '', 'x', ''])
        # 2. Dupla nova COM 2 atletas e capitão
        ws_dup.append(['Os Sem Saque', 'A', 'Carlos Simples', 'Sim', '', 'Não', '', ''])
        ws_dup.append(['Os Sem Saque', 'A', 'Lucas Simples', 'Não', '', 'Não', '', ''])
        # 3. Dupla nova SEM atletas -> cria normalmente com captain=None!
        ws_dup.append(['Dupla Nova Sem Elenco', 'A', '', '', '', '', '', ''])
        # 4. Dupla nova com 2 atletas sem marcar capitão -> 1º vira capitão
        ws_dup.append(['Rafael / Thiago', 'A', 'Rafael D1', '', '', 'Não', '', ''])
        ws_dup.append(['Rafael / Thiago', 'A', 'Thiago D2', '', '', 'Não', '', ''])

        buf = io.BytesIO()
        wb.save(buf)
        xlsx_bytes = buf.getvalue()

        t = KnockoutTournament.objects.create(
            club=self.club,
            name='Aberto de Tênis Simples & Duplas',
            tournament_type='knockout',
            competition_type=['simples', 'duplas'],
            scoring_system='sets_games',
            set_format='3_normal',
            start_date=date(2026, 12, 19),
            end_date=date(2026, 12, 22),
            match_duration=90,
            is_active=True,
        )

        rf = RequestFactory()
        req = rf.post('/admin/clubs/knockouttournament/add/')
        req.user = self.admin_user
        setattr(req, 'session', {})
        setattr(req, '_messages', FallbackStorage(req))

        ma = KnockoutTournamentAdmin(KnockoutTournament, AdminSite())
        f = SimpleUploadedFile('aberto.xlsx', xlsx_bytes, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        ok = ma._generate_knockout_bracket(req, t, f)
        self.assertTrue(ok)

        cat_simples = Category.objects.get(tournament=t, modality='simples', name='A')
        cat_duplas = Category.objects.get(tournament=t, modality='duplas', name='A')
        self.assertEqual(cat_simples.players.count(), 4)
        self.assertEqual(cat_duplas.players.count(), 4)

        # Verifica reutilização + criação sem elenco + team_type='dupla'
        self.assertEqual(Team.objects.filter(club=self.club, name__iexact='Dupla Falta').count(), 1)
        sem_elenco = Team.objects.get(club=self.club, name='Dupla Nova Sem Elenco')
        self.assertIsNone(sem_elenco.captain)
        self.assertEqual(sem_elenco.team_type, 'dupla')

        # Programação automática integrada sem conflito para Pedro (Simples A + Dupla Falta em Duplas A)
        ok_s, msg_s = generate_knockout_schedule(t.id)
        self.assertTrue(ok_s, msg_s)

        pedro_simples = Match.objects.filter(category=cat_simples, scheduled_datetime__isnull=False).filter(
            player_a=p_pedro
        ) | Match.objects.filter(category=cat_simples, scheduled_datetime__isnull=False).filter(
            player_b=p_pedro
        )
        pedro_duplas = Match.objects.filter(category=cat_duplas, scheduled_datetime__isnull=False).filter(
            team_a=dupla_falta
        ) | Match.objects.filter(category=cat_duplas, scheduled_datetime__isnull=False).filter(
            team_b=dupla_falta
        )
        pedro_all = sorted(list(pedro_simples) + list(pedro_duplas), key=lambda m: m.scheduled_datetime)
        self.assertEqual(len(pedro_all), 2)
        self.assertLessEqual(
            pedro_all[0].scheduled_datetime + timedelta(minutes=90),
            pedro_all[1].scheduled_datetime,
        )

        # Vitória por sets (6-3, 6-4) na semifinal de Duplas avança a dupla (winner_team) para a Final
        dup_semi = Match.objects.filter(category=cat_duplas, round_number=1, position_in_bracket=1).first()
        dup_final = Match.objects.get(category=cat_duplas, round_number=2)
        dup_semi.set1_a, dup_semi.set1_b = 6, 3
        dup_semi.set2_a, dup_semi.set2_b = 6, 4
        dup_semi.save()
        dup_final.refresh_from_db()
        self.assertEqual(dup_final.team_a_id, dup_semi.team_a_id)

        # Páginas públicas exibem Modalidades (Simples e Duplas) e Chave mostra 'Dupla Falta'
        resp_det = self.client.get(reverse('clubs:knockout_detail', args=[self.club.id, t.id]))
        self.assertEqual(resp_det.status_code, 200)
        html_det = resp_det.content.decode('utf-8')
        self.assertIn('Simples', html_det)
        self.assertIn('Duplas', html_det)

        resp_brk = self.client.get(reverse('clubs:knockout_bracket', args=[self.club.id, t.id, cat_duplas.id]))
        self.assertEqual(resp_brk.status_code, 200)
        self.assertIn('Dupla Falta', resp_brk.content.decode('utf-8'))

        # Calendário do parceiro Pedro (membro da Dupla Falta) exibe o jogo de Duplas!
        self.client.force_login(u_pedro)
        resp_cal = self.client.get(reverse('athlete_calendar'))
        self.assertEqual(resp_cal.status_code, 200)
        cal_matches = json.loads(resp_cal.context['matches_json'])
        self.assertTrue(any('Dupla Falta' in cm['title'] for cm in cal_matches))

    def test_admin_category_inline_and_category_manage_view(self):
        from .models import KnockoutTournament
        t = KnockoutTournament.objects.create(
            club=self.club,
            department=self.dept,
            name='Copa Mista Admin',
            tournament_type='knockout',
            competition_type=['simples', 'duplas'],
            scoring_system='sets_games',
            set_format='3_super',
        )
        cat_s = Category.objects.create(tournament=t, modality='simples', name='Cat A')
        cat_d = Category.objects.create(tournament=t, modality='duplas', name='Cat A')
        p1 = Player.objects.create(club=self.club, name='Rafael Nadal')
        dupla = Team.objects.create(club=self.club, department=self.dept, name='Dupla Campeã', team_type='dupla')
        TeamMember.objects.create(team=dupla, player=p1, role='captain')
        cp_s = CategoryPlayer.objects.create(category=cat_s, player=p1, is_seed=True, seed_number=1, group_name='A')
        cp_d = CategoryPlayer.objects.create(category=cat_d, team=dupla)

        self.client.force_login(self.admin_user)

        # 1. Página do Torneio no Admin lista inscritos expansíveis + link Gerenciar
        resp_t = self.client.get(reverse('admin:clubs_knockouttournament_change', args=[t.id]))
        self.assertEqual(resp_t.status_code, 200)
        html_t = resp_t.content.decode('utf-8')
        self.assertIn('Rafael Nadal', html_t)
        self.assertIn('Dupla Campeã', html_t)
        self.assertIn('Editar Dupla', html_t)
        self.assertIn(reverse('admin:clubs_category_change', args=[cat_s.id]), html_t)
        self.assertIn(reverse('admin:clubs_category_change', args=[cat_d.id]), html_t)
        self.assertIn(reverse('admin:clubs_categoryplayer_change', args=[cp_s.id]), html_t)
        self.assertIn(reverse('admin:clubs_categoryplayer_change', args=[cp_d.id]), html_t)

        # 2. Página da Categoria no Admin exibe CategoryPlayerInline e atalho de volta
        resp_cs = self.client.get(reverse('admin:clubs_category_change', args=[cat_s.id]))
        self.assertEqual(resp_cs.status_code, 200)
        html_cs = resp_cs.content.decode('utf-8')
        self.assertIn('Voltar para Copa Mista Admin', html_cs)
        self.assertIn('Editar Atleta', html_cs)

        resp_cd = self.client.get(reverse('admin:clubs_category_change', args=[cat_d.id]))
        self.assertEqual(resp_cd.status_code, 200)
        html_cd = resp_cd.content.decode('utf-8')
        self.assertIn('Editar Dupla', html_cd)
        self.assertIn('Rafael Nadal', html_cd)

        # 3. AJAX inline: listar opções, adicionar e remover participante direto no drawer da categoria
        p2 = Player.objects.create(club=self.club, name='Novak Djokovic')
        resp_opt = self.client.get(reverse('admin:clubs_knockouttournament_cat_options', args=[t.id, cat_s.id]))
        self.assertEqual(resp_opt.status_code, 200)
        opt_data = resp_opt.json()
        self.assertTrue(opt_data['ok'])
        self.assertTrue(any(it['name'] == 'Novak Djokovic' for it in opt_data['items']))
        self.assertFalse(any(it['name'] == 'Rafael Nadal' for it in opt_data['items']))

        resp_add = self.client.post(
            reverse('admin:clubs_knockouttournament_cat_add_participant', args=[t.id, cat_s.id]),
            {'participant_id': p2.id, 'group_name': 'B', 'is_seed': '1'},
        )
        self.assertEqual(resp_add.status_code, 200)
        add_data = resp_add.json()
        self.assertTrue(add_data['ok'])
        self.assertEqual(add_data['cat_count'], 2)
        self.assertEqual(add_data['entry']['name'], 'Novak Djokovic')
        self.assertEqual(add_data['entry']['group_name'], 'B')
        self.assertTrue(add_data['entry']['is_seed'])
        new_cp_id = add_data['entry']['cp_id']

        resp_rem = self.client.post(
            reverse('admin:clubs_knockouttournament_cat_remove_participant', args=[t.id, cat_s.id, new_cp_id])
        )
        self.assertEqual(resp_rem.status_code, 200)
        rem_data = resp_rem.json()
        self.assertTrue(rem_data['ok'])
        self.assertEqual(rem_data['cat_count'], 1)
        self.assertFalse(CategoryPlayer.objects.filter(pk=new_cp_id).exists())

        # 4. Cadastrar NOVO atleta e NOVA dupla na hora + editar badges (CS, Grupo, Pagamento)
        resp_new_p = self.client.post(
            reverse('admin:clubs_knockouttournament_cat_add_participant', args=[t.id, cat_s.id]),
            {'new_name': 'Carlos Alcaraz', 'group_name': 'C'},
        )
        self.assertEqual(resp_new_p.status_code, 200)
        d_new_p = resp_new_p.json()
        self.assertTrue(d_new_p['ok'])
        self.assertEqual(d_new_p['entry']['name'], 'Carlos Alcaraz')
        cp_alcaraz_id = d_new_p['entry']['cp_id']

        resp_edit = self.client.post(
            reverse('admin:clubs_knockouttournament_cat_edit_participant', args=[t.id, cat_s.id, cp_alcaraz_id]),
            {'is_seed': '1', 'group_name': 'A', 'payment_status': 'pending'},
        )
        self.assertEqual(resp_edit.status_code, 200)
        ed = resp_edit.json()
        self.assertTrue(ed['is_seed'])
        self.assertEqual(ed['group_name'], 'A')
        self.assertEqual(ed['payment_status'], 'pending')

        # Volta pagamento para approved para poder gerar chave
        self.client.post(
            reverse('admin:clubs_knockouttournament_cat_edit_participant', args=[t.id, cat_s.id, cp_alcaraz_id]),
            {'payment_status': 'approved'},
        )

        # 5. Criar nova dupla sem atletas e montar o Elenco inline (adicionar + remover)
        resp_new_d = self.client.post(
            reverse('admin:clubs_knockouttournament_cat_add_participant', args=[t.id, cat_d.id]),
            {'new_name': 'Dupla Relâmpago'},
        )
        self.assertEqual(resp_new_d.status_code, 200)
        d_new_d = resp_new_d.json()
        self.assertTrue(d_new_d['ok'])
        self.assertTrue(d_new_d['entry']['sub_missing'])
        new_team_id = d_new_d['entry']['team_id']

        resp_r_add = self.client.post(
            reverse('admin:clubs_knockouttournament_team_roster_add', args=[t.id, new_team_id]),
            {'new_player_name': 'Jannik Sinner'},
        )
        self.assertEqual(resp_r_add.status_code, 200)
        r_data = resp_r_add.json()
        self.assertTrue(r_data['ok'])
        self.assertFalse(r_data['is_empty'])
        self.assertIn('Jannik Sinner', r_data['summary_text'])
        sinner_pid = r_data['members'][0]['player_id']

        resp_r_rem = self.client.post(
            reverse('admin:clubs_knockouttournament_team_roster_remove', args=[t.id, new_team_id, sinner_pid])
        )
        self.assertEqual(resp_r_rem.status_code, 200)
        self.assertTrue(resp_r_rem.json()['is_empty'])

        # 6. Gerar chave + listar e salvar placar/agendamento inline no drawer de Partidas
        self.client.post(reverse('admin:clubs_knockouttournament_gerar_chaves', args=[t.id]))
        resp_m_list = self.client.get(reverse('admin:clubs_knockouttournament_cat_matches', args=[t.id, cat_s.id]))
        self.assertEqual(resp_m_list.status_code, 200)
        m_data = resp_m_list.json()
        self.assertTrue(m_data['ok'])
        self.assertEqual(len(m_data['matches']), 1)
        m_id = m_data['matches'][0]['id']

        resp_m_save = self.client.post(
            reverse('admin:clubs_knockouttournament_cat_match_save', args=[t.id, cat_s.id, m_id]),
            {
                'sets_a': '2',
                'sets_b': '0',
                'set1_a': '6',
                'set1_b': '3',
                'set2_a': '6',
                'set2_b': '4',
                'court_id': str(self.court.id),
                'scheduled_local': '2026-06-10T18:30',
            },
        )
        self.assertEqual(resp_m_save.status_code, 200)
        ms = resp_m_save.json()
        self.assertTrue(ms['ok'])
        self.assertEqual(ms['matches'][0]['status'], 'completed')
        self.assertEqual(ms['matches'][0]['winner_side'], 'a')
        self.assertEqual(ms['matches'][0]['scheduled_local'], '2026-06-10T18:30')

    def test_manual_tournament_admin_buttons_knockout_and_ranking(self):
        from .models import KnockoutTournament, RankingTournament
        from datetime import date, time

        self.club.weekday_open = time(8, 0)
        self.club.weekday_close = time(22, 0)
        self.club.saturday_open = time(8, 0)
        self.club.saturday_close = time(22, 0)
        self.club.sunday_open = time(8, 0)
        self.club.sunday_close = time(22, 0)
        self.club.save()

        self.client.force_login(self.admin_user)

        # Garante quadra de tênis/eliminatório vinculada ao esporte
        tennis_dept = Department.objects.create(
            club=self.club, name='Tênis Manual', sport_type='individual', is_active=True
        )
        Court.objects.create(
            club=self.club, department=tennis_dept, name='Quadra Manual 1',
            is_ranking_court=True, is_knockout_court=True, is_friendly_court=True,
        )

        # 1. Eliminatório manual (Simples + Duplas)
        ko = KnockoutTournament.objects.create(
            club=self.club,
            department=tennis_dept,
            name='Eliminatório Manual Misto',
            tournament_type='knockout',
            competition_type=['simples', 'duplas'],
            scoring_system='sets_games',
            set_format='3_super',
            start_date=date(2026, 6, 6),
            end_date=date(2026, 6, 7),
            match_duration=60,
        )
        cat_ko_s = Category.objects.create(tournament=ko, modality='simples', name='A')
        cat_ko_d = Category.objects.create(tournament=ko, modality='duplas', name='A')
        players_ko = [Player.objects.create(club=self.club, name=f'Atleta KO {i}') for i in range(1, 5)]
        for idx, p in enumerate(players_ko):
            CategoryPlayer.objects.create(category=cat_ko_s, player=p, is_seed=(idx == 0), seed_number=(1 if idx == 0 else None))
        teams_ko = [
            Team.objects.create(club=self.club, department=tennis_dept, name=f'Dupla KO {i}', team_type='dupla')
            for i in range(1, 5)
        ]
        for tm in teams_ko:
            CategoryPlayer.objects.create(category=cat_ko_d, team=tm)

        # Tela do torneio exibe botões rápidos
        resp_ko_get = self.client.get(reverse('admin:clubs_knockouttournament_change', args=[ko.id]))
        self.assertEqual(resp_ko_get.status_code, 200)
        html_ko = resp_ko_get.content.decode('utf-8')
        self.assertIn('Gerar Chaveamento', html_ko)
        self.assertIn('Gerar Chave + Programação', html_ko)

        # POST Gerar Chave + Programação gera chaves de Simples e Duplas + agenda jogos!
        resp_ko_post = self.client.post(reverse('admin:clubs_knockouttournament_gerar_tudo', args=[ko.id]))
        self.assertEqual(resp_ko_post.status_code, 302)
        self.assertEqual(Match.objects.filter(category=cat_ko_s).count(), 3)
        self.assertEqual(Match.objects.filter(category=cat_ko_d).count(), 3)
        self.assertGreaterEqual(Match.objects.filter(tournament=ko, scheduled_datetime__isnull=False).count(), 4)

        # 2. Sazonal (Pontos Corridos) manual (Simples + Duplas)
        rk = RankingTournament.objects.create(
            club=self.club,
            department=tennis_dept,
            name='Ranking Manual Misto',
            tournament_type='ranking',
            season_format='pontos_corridos',
            competition_type=['simples', 'duplas'],
            scoring_system='sets_games',
            set_format='3_super',
        )
        cat_rk_s = Category.objects.create(tournament=rk, modality='simples', name='A')
        cat_rk_d = Category.objects.create(tournament=rk, modality='duplas', name='A')
        for p in players_ko:
            CategoryPlayer.objects.create(category=cat_rk_s, player=p)
        for tm in teams_ko:
            CategoryPlayer.objects.create(category=cat_rk_d, team=tm)

        resp_rk_get = self.client.get(reverse('admin:clubs_rankingtournament_change', args=[rk.id]))
        self.assertEqual(resp_rk_get.status_code, 200)
        self.assertIn('Gerar Rodadas', resp_rk_get.content.decode('utf-8'))

        resp_rk_post = self.client.post(reverse('admin:clubs_rankingtournament_gerar_rodadas', args=[rk.id]))
        self.assertEqual(resp_rk_post.status_code, 302)
        # 4 participantes todos-contra-todos = 6 jogos cada categoria!
        self.assertEqual(Match.objects.filter(category=cat_rk_s).count(), 6)
        self.assertEqual(Match.objects.filter(category=cat_rk_d).count(), 6)

    def test_friendly_matches_segregated_by_sport(self):
        tennis_dept = Department.objects.create(
            club=self.club, name='Tênis Segregado', sport_type='individual', is_active=True
        )
        u_cap = User.objects.create_user('cap_seg', 'cap_seg@test.com', 'pass1234')
        u_cap.profile.terms_accepted = True
        u_cap.profile.save()
        p_cap = Player.objects.create(club=self.club, user=u_cap, name='Capitão Multi')

        t_fut1 = Team.objects.create(club=self.club, department=self.dept, name='Kashima Fut', captain=p_cap)
        t_fut2 = Team.objects.create(club=self.club, department=self.dept, name='Ranca Toco Fut')
        t_ten1 = Team.objects.create(club=self.club, department=tennis_dept, name='Dupla Falta Ten', team_type='dupla', captain=p_cap)
        t_ten2 = Team.objects.create(club=self.club, department=tennis_dept, name='Dupla Ace Ten', team_type='dupla')

        Match.objects.create(
            club=self.club, department=self.dept, is_friendly=True, friendly_status='accepted',
            team_a=t_fut1, team_b=t_fut2, round_number=1, phase='Amistoso', status='pending',
        )
        t_fut_tourn = Tournament.objects.create(
            club=self.club, department=self.dept, name='Liga Fut', tournament_type='ranking',
            competition_type=['equipes'], scoring_system='direct_score',
            allow_player_scheduling=True, allow_player_results=True, is_active=True,
        )
        c_fut = Category.objects.create(tournament=t_fut_tourn, modality='equipes', name='Série A')
        Match.objects.create(
            tournament=t_fut_tourn, category=c_fut, club=self.club, department=self.dept,
            is_friendly=False, team_a=t_fut1, team_b=t_fut2, round_number=1, phase='Rodada 1', status='pending',
        )

        self.client.force_login(u_cap)
        url_ten = f"{reverse('clubs:club_friendlies', args=[self.club.id])}?esporte={tennis_dept.id}"
        resp = self.client.get(url_ten)
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        self.assertIn('Dupla Falta Ten', html)
        self.assertIn('Dupla Ace Ten', html)
        self.assertNotIn('Kashima Fut', html)
        self.assertNotIn('Ranca Toco Fut', html)
        self.assertNotIn('Liga Fut', html)
        self.assertEqual(resp.context['default_scoring'], 'sets_games')

    def test_individual_friendly_full_flow_and_player_sports_profile(self):
        tennis_dept = Department.objects.create(
            club=self.club, name='Tênis Individual', sport_type='individual', is_active=True
        )
        tennis_court = Court.objects.create(
            club=self.club, department=tennis_dept, name='Quadra Tênis 1',
            is_ranking_court=True, is_knockout_court=True, is_friendly_court=True,
        )

        u1 = User.objects.create_user('tenista_a', 'ta@test.com', 'pass1234')
        u2 = User.objects.create_user('tenista_b', 'tb@test.com', 'pass1234')
        u3 = User.objects.create_user('futebolista_c', 'fc@test.com', 'pass1234')
        for u in (u1, u2, u3):
            u.profile.terms_accepted = True
            u.profile.save()

        p1 = Player.objects.create(club=self.club, user=u1, name='Gustavo Kuerten')
        p2 = Player.objects.create(club=self.club, user=u2, name='Roger Federer')
        p3 = Player.objects.create(club=self.club, user=u3, name='Romário Futebol')

        # Romário só joga Futebol; Guga e Roger jogam Tênis (Guga marcado via Meu Perfil!)
        p3.departments.add(self.dept)
        p2.departments.add(tennis_dept)

        # Mesmo sem nenhuma equipe cadastrada, Tênis suporta amistosos (menu + aba) e /clubes/amistosos/ mostra formulário individual
        self.assertTrue(tennis_dept.supports_friendlies)
        self.client.force_login(u2)
        resp_direct = self.client.get(reverse('clubs:friendly_matches'))
        self.assertEqual(resp_direct.status_code, 200)
        self.assertIn('create_friendly_individual', resp_direct.content.decode('utf-8'))
        self.assertIn('Simples (Individual)', resp_direct.content.decode('utf-8'))

        self.client.force_login(u1)
        resp_prof = self.client.post(
            reverse('athlete_dashboard'),
            {
                'update_profile': '1',
                'first_name': 'Gustavo',
                'last_name': 'Kuerten',
                'email': 'ta@test.com',
                f'has_sports_field_{p1.id}': '1',
                f'player_departments_{p1.id}': [str(tennis_dept.id), str(self.dept.id)],
            },
        )
        self.assertEqual(resp_prof.status_code, 302)
        self.assertTrue(p1.departments.filter(id=tennis_dept.id).exists())
        self.assertTrue(p1.departments.filter(id=self.dept.id).exists())

        # Abre Amistosos em Tênis: lista Roger, NÃO lista Romário (só Futebol)
        url_ten = f"{reverse('clubs:club_friendlies', args=[self.club.id])}?esporte={tennis_dept.id}"
        resp_get = self.client.get(url_ten)
        self.assertEqual(resp_get.status_code, 200)
        html_get = resp_get.content.decode('utf-8')
        self.assertIn('Simples (Individual)', html_get)
        self.assertIn('Roger Federer', html_get)
        self.assertNotIn('Romário Futebol', html_get)

        # 0. Conflito de horário: existe um jogo de torneio na Quadra Tênis 1 em future_date 08:00 -> deve bloquear!
        future_date = (timezone.localdate() + timedelta(days=5)).strftime('%Y-%m-%d')
        t_exist = Tournament.objects.create(
            club=self.club, department=tennis_dept, name='Torneio Existente',
            tournament_type='knockout', competition_type=['simples'],
            scoring_system='sets_games', set_format='3_super', match_duration=90,
        )
        c_exist = Category.objects.create(tournament=t_exist, modality='simples', name='A')
        p_t1 = Player.objects.create(club=self.club, name='David Torneio')
        p_t2 = Player.objects.create(club=self.club, name='Julio Torneio')
        from datetime import datetime
        dt_conflict = timezone.make_aware(datetime.strptime(f'{future_date} 08:00', '%Y-%m-%d %H:%M'))
        Match.objects.create(
            tournament=t_exist, category=c_exist, club=self.club, department=tennis_dept,
            player_a=p_t1, player_b=p_t2, round_number=1, phase='Semifinal',
            court=tennis_court, scheduled_datetime=dt_conflict, schedule_status='agendado', status='pending',
        )

        resp_conflict = self.client.post(
            url_ten,
            {
                'action': 'create_friendly_individual',
                'club_id': self.club.id,
                'esporte': tennis_dept.id,
                'player_b_id': p2.id,
                'scoring_system': 'sets_games',
                'set_format': '3_super',
                'court_id': tennis_court.id,
                'date': future_date,
                'time': '08:00',
            },
        )
        self.assertEqual(resp_conflict.status_code, 302)
        self.assertFalse(Match.objects.filter(is_friendly=True, player_a=p1, player_b=p2).exists())

        # 1. Guga convida Roger para amistoso individual com Formato de Sets definido (horário livre)
        resp_inv = self.client.post(
            url_ten,
            {
                'action': 'create_friendly_individual',
                'club_id': self.club.id,
                'esporte': tennis_dept.id,
                'player_b_id': p2.id,
                'scoring_system': 'sets_games',
                'set_format': '3_super',
            },
        )
        self.assertEqual(resp_inv.status_code, 302)
        m = Match.objects.get(is_friendly=True, player_a=p1, player_b=p2)
        self.assertEqual(m.department_id, tennis_dept.id)
        self.assertEqual(m.friendly_status, 'pending_invite')
        self.assertEqual(m.friendly_set_format, '3_super')
        self.assertEqual(m.effective_sets_to_win, 2)

        # 2. Roger aceita convite
        self.client.force_login(u2)
        resp_acc = self.client.post(url_ten, {'action': 'accept_friendly', 'match_id': m.id, 'esporte': tennis_dept.id})
        self.assertEqual(resp_acc.status_code, 302)
        m.refresh_from_db()
        self.assertEqual(m.friendly_status, 'accepted')

        # 3. Guga propõe horário na quadra de Tênis e Roger confirma
        future_date = (timezone.localdate() + timedelta(days=5)).strftime('%Y-%m-%d')
        self.client.force_login(u1)
        self.client.post(
            reverse('clubs:team_match_schedule_action', args=[m.id]),
            {'action': 'propose_schedule', 'date': future_date, 'time': '19:00', 'court_id': tennis_court.id, 'next': url_ten},
        )
        self.client.force_login(u2)
        self.client.post(
            reverse('clubs:team_match_schedule_action', args=[m.id]),
            {'action': 'accept_schedule', 'next': url_ten},
        )
        m.refresh_from_db()
        self.assertEqual(m.schedule_status, 'agendado')
        self.assertEqual(m.court_id, tennis_court.id)

        # 4. Guga lança placar 6-3, 6-4 e Roger aprova -> partida concluída!
        self.client.force_login(u1)
        self.client.post(
            reverse('clubs:team_match_result_action', args=[m.id]),
            {'action': 'report_result', 'set1_a': '6', 'set1_b': '3', 'set2_a': '6', 'set2_b': '4', 'next': url_ten},
        )
        self.client.force_login(u2)
        self.client.post(
            reverse('clubs:team_match_result_action', args=[m.id]),
            {'action': 'approve_result', 'next': url_ten},
        )
        m.refresh_from_db()
        self.assertEqual(m.status, 'completed')
        self.assertEqual(m.winner_id, p1.id)
        self.assertEqual((m.sets_a, m.sets_b), (2, 0))

        # 5. Aparece na aba pública de Amistosos de Tênis
        resp_pub = self.client.get(reverse('clubs:department_detail', args=[self.club.id, tennis_dept.id]) + '?tab=friendlies')
        self.assertEqual(resp_pub.status_code, 200)
        self.assertIn('Gustavo Kuerten', resp_pub.content.decode('utf-8'))
        self.assertIn('Roger Federer', resp_pub.content.decode('utf-8'))

    def test_athlete_calendar_modal_schedules_all_types(self):
        from datetime import time
        from core.models import Message

        # Configura horário de funcionamento e Cor de Destaque do clube
        self.club.highlight_color = '#f59e0b'
        self.club.weekday_open = time(7, 0)
        self.club.weekday_close = time(22, 0)
        self.club.saturday_open = time(7, 0)
        self.club.saturday_close = time(22, 0)
        self.club.sunday_open = time(7, 0)
        self.club.sunday_close = time(22, 0)
        self.club.save()

        tennis_dept = Department.objects.create(
            club=self.club, sport_type='individual', name='Tênis Cal', is_active=True
        )
        fut_dept = self.dept
        tennis_court = Court.objects.create(
            club=self.club, department=tennis_dept, name='Quadra 1 Tênis',
            is_friendly_court=True, is_ranking_court=True, is_knockout_court=True
        )
        fut_court = Court.objects.create(
            club=self.club, department=fut_dept, name='Campo 1 Futebol',
            is_friendly_court=True, is_ranking_court=True, is_knockout_court=True
        )

        u1 = User.objects.create_user('cal_u1', 'cal_u1@test.com', 'pw1234', first_name='Rafael', last_name='Nadal')
        u2 = User.objects.create_user('cal_u2', 'cal_u2@test.com', 'pw1234', first_name='Novak', last_name='Djokovic')
        for u in (u1, u2):
            u.profile.terms_accepted = True
            u.profile.save()
        p1 = Player.objects.create(user=u1, club=self.club, name='Rafael Nadal')
        p2 = Player.objects.create(user=u2, club=self.club, name='Novak Djokovic')
        p1.departments.add(tennis_dept, fut_dept)
        p2.departments.add(tennis_dept, fut_dept)

        team_a = Team.objects.create(club=self.club, department=fut_dept, name='Real Cal FC', captain=p1)
        team_b = Team.objects.create(club=self.club, department=fut_dept, name='Barca Cal FC', captain=p2)

        # Cria um jogo de torneio já agendado às 10:00 na Quadra 1 Tênis para testar bloqueio de conflito
        future_date = (timezone.localdate() + timedelta(days=5)).strftime('%Y-%m-%d')
        t_tour = Tournament.objects.create(
            club=self.club, department=tennis_dept, name='Torneio Cal',
            tournament_type='knockout', competition_type=['simples'],
            scoring_system='sets_games', allow_player_scheduling=True, is_active=True
        )
        t_cat = Category.objects.create(tournament=t_tour, modality='simples', name='A')
        dt_busy = timezone.make_aware(timezone.datetime.strptime(f"{future_date} 10:00", "%Y-%m-%d %H:%M"))
        Match.objects.create(
            tournament=t_tour, category=t_cat, club=self.club, department=tennis_dept,
            player_a=p1, player_b=p2, round_number=1, phase='Final',
            court=tennis_court, scheduled_datetime=dt_busy, schedule_status='agendado', status='pending'
        )

        cal_url = reverse('athlete_calendar')
        self.client.force_login(u1)

        # 1. GET do calendário carrega contextos de Novo Amistoso
        resp_get = self.client.get(cal_url)
        self.assertEqual(resp_get.status_code, 200)
        html = resp_get.content.decode('utf-8')
        self.assertIn('Novo Amistoso', html)
        self.assertIn('#f59e0b', html)
        self.assertIn('Novak Djokovic', html)
        self.assertIn('Barca Cal FC', html)

        # 2. Tentativa de criar amistoso simples no mesmo horário/quadra do torneio é bloqueada
        resp_conflict = self.client.post(cal_url, {
            'create_calendar_friendly': '1',
            'friendly_club_id': self.club.id,
            'friendly_department_id': tennis_dept.id,
            'friendly_mode': 'simples',
            'friendly_player_b_id': p2.id,
            'friendly_scoring_system': 'sets_games',
            'friendly_set_format': '3_super',
            'date': future_date,
            'time': '10:30',
            'court': tennis_court.id,
        })
        self.assertEqual(resp_conflict.status_code, 302)
        self.assertFalse(Match.objects.filter(is_friendly=True, player_a=p1, player_b=p2).exists())

        # 3. Criar amistoso simples em horário livre (14:00) funciona e notifica adversário
        resp_sim = self.client.post(cal_url, {
            'create_calendar_friendly': '1',
            'friendly_club_id': self.club.id,
            'friendly_department_id': tennis_dept.id,
            'friendly_mode': 'simples',
            'friendly_player_b_id': p2.id,
            'friendly_scoring_system': 'sets_games',
            'friendly_set_format': '3_super',
            'date': future_date,
            'time': '14:00',
            'court': tennis_court.id,
        })
        self.assertEqual(resp_sim.status_code, 302)
        m_sim = Match.objects.get(is_friendly=True, player_a=p1, player_b=p2)
        self.assertEqual(m_sim.friendly_status, 'pending_invite')
        self.assertEqual(m_sim.schedule_status, 'aguardando_adversario')
        self.assertEqual(m_sim.proposed_court_id, tennis_court.id)
        self.assertEqual(m_sim.friendly_set_format, '3_super')
        self.assertTrue(Message.objects.filter(recipient=u2, related_match=m_sim).exists())

        # 4. Adversário aceita o agendamento/convite diretamente pelo calendário
        self.client.force_login(u2)
        resp_acc_sim = self.client.post(cal_url, {
            'accept_schedule': '1',
            'match_id': m_sim.id,
        })
        self.assertEqual(resp_acc_sim.status_code, 302)
        m_sim.refresh_from_db()
        self.assertEqual(m_sim.schedule_status, 'agendado')
        self.assertEqual(m_sim.friendly_status, 'accepted')
        self.assertEqual(m_sim.court_id, tennis_court.id)

        # 5. Criar amistoso de equipe (Futebol) pelo modal do calendário e capitão adversário aceitar
        self.client.force_login(u1)
        resp_team = self.client.post(cal_url, {
            'create_calendar_friendly': '1',
            'friendly_club_id': self.club.id,
            'friendly_department_id': fut_dept.id,
            'friendly_mode': 'team',
            'friendly_team_a_id': team_a.id,
            'friendly_team_b_id': team_b.id,
            'friendly_scoring_system': 'direct_score',
            'date': future_date,
            'time': '18:00',
            'court': fut_court.id,
        })
        self.assertEqual(resp_team.status_code, 302)
        m_team = Match.objects.get(is_friendly=True, team_a=team_a, team_b=team_b)
        self.assertEqual(m_team.friendly_status, 'pending_invite')
        self.assertEqual(m_team.schedule_status, 'aguardando_adversario')
        self.assertEqual(m_team.proposed_court_id, fut_court.id)
        self.assertIsNone(m_team.friendly_set_format)

        self.client.force_login(u2)
        resp_acc_team = self.client.post(cal_url, {
            'accept_schedule': '1',
            'match_id': m_team.id,
        })
        self.assertEqual(resp_acc_team.status_code, 302)
        m_team.refresh_from_db()
        self.assertEqual(m_team.schedule_status, 'agendado')
        self.assertEqual(m_team.friendly_status, 'accepted')
        self.assertEqual(m_team.court_id, fut_court.id)
