import math
import random
import re
import threading
import unicodedata
from collections import OrderedDict
import openpyxl
from django.db import transaction
from django.contrib.auth.models import User
from django.utils.crypto import get_random_string
from django.core.mail import EmailMessage, get_connection, send_mail
from django.conf import settings
from .models import Match, Category, CategoryPlayer, Player, Team, TeamMember

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _is_valid_email(email):
    return bool(email and _EMAIL_RE.match(str(email).strip()))


def _send_emails_in_background(email_payloads):
    if not email_payloads:
        return

    def _worker(payloads):
        try:
            connection = get_connection(fail_silently=True)
            messages = [
                EmailMessage(subject=subj, body=body, from_email=from_email, to=to_list)
                for subj, body, from_email, to_list in payloads
            ]
            connection.send_messages(messages)
        except Exception:
            pass

    threading.Thread(target=_worker, args=(list(email_payloads),), daemon=True).start()


def _norm(text):
    if text is None:
        return ""
    s = str(text).strip().lower()
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    return " ".join(s.split())


def _is_truthy_cell(val):
    return _norm(val) in {"sim", "s", "yes", "y", "1", "true", "verdadeiro", "x"}


def _normalize_group_label(val):
    if val is None:
        return None
    raw = str(val).strip()
    if not raw or raw.lower() == "nan":
        return None
    n = _norm(raw)
    for prefix in ("grupo ", "group ", "chave "):
        if n.startswith(prefix):
            n = n[len(prefix):].strip()
    if not n:
        return None
    if n.isdigit():
        num = int(n)
        if 1 <= num <= 26:
            return chr(64 + num)
    return n.upper()[:20]


def pick_workbook_sheet(wb, is_team_based=False, modality=None):
    """
    Seleciona automaticamente a aba correta de uma planilha unificada com abas
    ('Individuais', 'Duplas', 'Equipes', 'Instruções'), mantendo 100% de compatibilidade
    com planilhas antigas de aba única.
    """
    team_names = {"equipes", "equipe", "coletivos", "coletivo", "times", "teams"}
    doubles_names = {"duplas", "dupla", "doubles", "double"}
    indiv_names = {"individuais", "individual", "atletas", "simples"}
    ignore_names = {"instrucoes", "instrucao", "ajuda", "help"}

    if modality == "duplas":
        for name in wb.sheetnames:
            if _norm(name) in doubles_names:
                return wb[name]
        active = wb.active
        for row in active.iter_rows(max_row=5, values_only=True):
            normed = {_norm(c) for c in (row or [])}
            if any(k in normed for k in {"nome da dupla", "dupla", "atleta 1", "jogador 1"}):
                return active
        return None

    if modality == "equipes" or (modality is None and is_team_based):
        for name in wb.sheetnames:
            if _norm(name) in team_names:
                return wb[name]
        active = wb.active
        for row in active.iter_rows(max_row=5, values_only=True):
            if any(_norm(c) in {"nome da equipe", "equipe", "equipe a", "time", "nome do time"} for c in (row or [])):
                return active
        return None

    for name in wb.sheetnames:
        if _norm(name) in indiv_names:
            return wb[name]
    for name in wb.sheetnames:
        if _norm(name) not in team_names and _norm(name) not in doubles_names and _norm(name) not in ignore_names:
            return wb[name]
    return wb.active


def _get_or_create_player_for_import(
    request, tournament, pname, pemail=None, pverificado=False, pending_emails=None, warnings_list=None
):
    player = None
    user = None

    pemail = str(pemail).strip() if pemail else None
    if pemail and not _is_valid_email(pemail):
        if warnings_list is not None:
            warnings_list.append(
                f"E-mail inválido ignorado para o atleta '{pname}': '{pemail}' "
                f"(o atleta foi cadastrado normalmente, mas sem vínculo de e-mail)."
            )
        pemail = None

    if pemail:
        user = User.objects.filter(email=pemail).first() or User.objects.filter(username=pemail).first()
        if user:
            existing_any_player = Player.objects.filter(user=user).first()
            if existing_any_player:
                pname = existing_any_player.name
            player = Player.objects.filter(user=user, club=tournament.club).first()

    if not player:
        player = Player.objects.filter(club=tournament.club, name__iexact=pname).first()
    if not player:
        player = Player.objects.create(
            club=tournament.club,
            department=tournament.department,
            name=pname,
        )

    if user and not player.user:
        player.user = user
        player.save(update_fields=["user"])

    if pemail and not player.user:
        if not user:
            from allauth.account.models import EmailAddress
            from core.utils import generate_friendly_username

            friendly_username = generate_friendly_username(pname, pemail)
            initial_password = get_random_string(8)
            user = User.objects.create_user(username=friendly_username, email=pemail, password=initial_password)
            user.first_name = pname.split()[0]
            user.save()

            email_address = EmailAddress.objects.create(
                user=user,
                email=pemail,
                verified=pverificado,
                primary=True,
            )

            subject = f"Bem-vindo(a) ao {tournament.club.name}"
            message = (
                f"Olá {pname},\n\n"
                f"Seu cadastro no {tournament.name} do {tournament.club.name} foi criado.\n\n"
                f"Entre com seu usuário {friendly_username} ou seu email {pemail}.\n"
                f"Sua senha inicial de acesso é: {initial_password}\n\n"
                f"Sugerimos que ao acessar o Painel de Atleta na aba Meu Perfil faça a redefinição de sua senha.\n\n"
                f"Obrigado e um ótimo torneio!\n\n"
            )
            if pverificado:
                message += "Sua conta já está ativada e pronta para uso."
            else:
                message += "Você receberá em instantes um e-mail com um link para confirmar e ativar sua conta."

            if pending_emails is not None:
                pending_emails.append((subject, message, settings.DEFAULT_FROM_EMAIL, [pemail]))
            else:
                try:
                    send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [pemail], fail_silently=True)
                except Exception:
                    pass

            if not pverificado:
                def _send_conf(ea=email_address, req=request):
                    try:
                        ea.send_confirmation(req)
                    except Exception:
                        pass
                if pending_emails is not None:
                    transaction.on_commit(lambda: threading.Thread(target=_send_conf, daemon=True).start())
                else:
                    _send_conf()

        player.user = user
        player.save(update_fields=["user"])

    if user:
        from core.models import PlayerLinkRequest
        existing_reqs = PlayerLinkRequest.objects.filter(user=user, club=tournament.club, player=player)
        if not existing_reqs.exists():
            PlayerLinkRequest.objects.create(
                user=user, club=tournament.club, player=player, status="approved"
            )
        elif not existing_reqs.filter(status="approved").exists():
            req = existing_reqs.first()
            req.status = "approved"
            req.save(update_fields=["status"])

    return player


@transaction.atomic
def import_teams_from_workbook(request, tournament, excel_file, mode="ranking", modality="equipes", workbook=None):
    """
    Importa equipes ou duplas (ambas usando o modelo unificado Team) das abas 'Equipes' ou 'Duplas'
    de planilha_torneio.xlsx.
    - Se a equipe/dupla já existe no clube (mesmo nome, case-insensitive), reaproveita cadastro, escudo e elenco!
    - Se não existe e vier sem atletas, cria a equipe/dupla (sem capitão) para preencher elenco depois.
    - Se vier com atletas, cria/vincula atletas e define o capitão.
    - Gera rodadas (mode='ranking', 1 ou 2 fases) ou chaveamento eliminatório (mode='knockout').
    """
    is_duplas = (modality == "duplas")
    sheet_label = "Duplas" if is_duplas else "Equipes"
    entity_plural = "dupla(s)" if is_duplas else "equipe(s)"

    wb = workbook or openpyxl.load_workbook(excel_file)
    sheet = pick_workbook_sheet(wb, modality=modality)
    if sheet is None:
        return False, f"A aba '{sheet_label}' não foi encontrada na planilha. Baixe o modelo atualizado e preencha a aba '{sheet_label}'.", []

    headers = {}
    # Estrutura: {cat_name: OrderedDict({norm_team_name: {'name': str, 'is_seed': bool, 'athletes': [...]}})}
    categories_map = OrderedDict()

    for row in sheet.iter_rows(values_only=True):
        if not row or not any(row):
            continue

        if not headers:
            temp = {}
            for idx, val in enumerate(row):
                nval = _norm(val)
                if not nval:
                    continue
                if nval in {"nome da equipe", "equipe", "nome da dupla", "dupla", "nome da equipe / dupla", "time", "nome do time", "team"}:
                    temp["equipe"] = idx
                elif nval in {"categoria", "cat"}:
                    temp["categoria"] = idx
                elif nval in {"nome do atleta", "atleta", "jogador", "nome"}:
                    temp["atleta"] = idx
                elif "capitao" in nval or nval == "captain":
                    temp["capitao"] = idx
                elif nval in {"camisa", "no camisa", "n camisa", "numero", "jersey"}:
                    temp["camisa"] = idx
                elif nval in {"e-mail", "email", "e mail"}:
                    temp["email"] = idx
                elif "verificado" in nval or nval == "verified":
                    temp["verificado"] = idx
                elif "cabeca de chave" in nval or nval == "seed":
                    temp["seed"] = idx
                elif nval in {"grupo", "group", "chave"}:
                    temp["grupo"] = idx
            if "equipe" in temp:
                headers = temp
            continue

        def _cell(key):
            idx = headers.get(key)
            if idx is None or len(row) <= idx or row[idx] is None:
                return ""
            val = str(row[idx]).strip()
            return "" if val.lower() == "nan" else val

        team_name = _cell("equipe")
        if not team_name:
            continue

        cat_name = _cell("categoria") or "Geral"
        athlete_name = _cell("atleta")
        is_captain = _is_truthy_cell(_cell("capitao"))
        jersey_raw = _cell("camisa")
        jersey_num = int(float(jersey_raw)) if jersey_raw.replace(".", "", 1).isdigit() else None
        pemail = _cell("email") or None
        pverificado = _is_truthy_cell(_cell("verificado"))
        is_seed = _is_truthy_cell(_cell("seed"))
        group_label = _normalize_group_label(_cell("grupo"))

        if cat_name not in categories_map:
            categories_map[cat_name] = OrderedDict()
        tkey = _norm(team_name)
        if tkey not in categories_map[cat_name]:
            categories_map[cat_name][tkey] = {
                "name": team_name,
                "is_seed": False,
                "group": group_label,
                "athletes": [],
            }
        if is_seed:
            categories_map[cat_name][tkey]["is_seed"] = True
        if group_label and not categories_map[cat_name][tkey].get("group"):
            categories_map[cat_name][tkey]["group"] = group_label
        if athlete_name:
            categories_map[cat_name][tkey]["athletes"].append({
                "name": athlete_name,
                "is_captain": is_captain,
                "jersey": jersey_num,
                "email": pemail,
                "verified": pverificado,
            })

    if not headers:
        col_hint = "Nome da Dupla" if is_duplas else "Nome da Equipe"
        return False, f"A coluna '{col_hint}' não foi encontrada na aba '{sheet_label}'.", []

    if not categories_map:
        return False, f"Nenhuma entrada preenchida foi encontrada na aba '{sheet_label}'.", []

    warnings_list = []
    pending_emails = []
    reused_teams = 0
    created_teams = 0
    linked_athletes = 0
    affected_categories = []

    for cat_name, teams_dict in categories_map.items():
        category, _ = Category.objects.get_or_create(tournament=tournament, modality=modality, name=cat_name)
        seed_counter = 0
        enrolled_count = 0

        for tkey, tdata in teams_dict.items():
            tname = tdata["name"]
            athletes_data = tdata["athletes"]
            existing_team = Team.objects.filter(club=tournament.club, name__iexact=tname).first()

            if existing_team:
                team = existing_team
                reused_teams += 1
                listed_players = []
                for adata in athletes_data:
                    player = _get_or_create_player_for_import(
                        request,
                        tournament,
                        adata["name"],
                        adata["email"],
                        adata["verified"],
                        pending_emails=pending_emails,
                        warnings_list=warnings_list,
                    )
                    listed_players.append(player)
                    linked_athletes += 1
                    member_defaults = {}
                    if adata["jersey"] is not None:
                        member_defaults["jersey_number"] = adata["jersey"]
                    if adata["is_captain"]:
                        member_defaults["role"] = "captain"
                    member, created_m = TeamMember.objects.get_or_create(
                        team=team,
                        player=player,
                        defaults={"role": "captain" if adata["is_captain"] else "player", "jersey_number": adata["jersey"]},
                    )
                    if not created_m and member_defaults:
                        for k, v in member_defaults.items():
                            setattr(member, k, v)
                        member.save()
                    if adata["is_captain"] and team.captain_id != player.id:
                        old_cap_id = team.captain_id
                        team.captain = player
                        team.save()
                        if old_cap_id:
                            TeamMember.objects.filter(team=team, player_id=old_cap_id).update(role="player")
            else:
                listed_players = []
                captain_player = None
                for adata in athletes_data:
                    player = _get_or_create_player_for_import(
                        request,
                        tournament,
                        adata["name"],
                        adata["email"],
                        adata["verified"],
                        pending_emails=pending_emails,
                        warnings_list=warnings_list,
                    )
                    listed_players.append((player, adata))
                    linked_athletes += 1
                    if adata["is_captain"] and captain_player is None:
                        captain_player = player

                if captain_player is None and listed_players:
                    captain_player = listed_players[0][0]

                team = Team.objects.create(
                    club=tournament.club,
                    department=tournament.department,
                    team_type="dupla" if is_duplas else "equipe",
                    name=tname,
                    captain=captain_player,
                )
                created_teams += 1

                for player, adata in listed_players:
                    role = "captain" if (captain_player and player.id == captain_player.id) else "player"
                    TeamMember.objects.update_or_create(
                        team=team,
                        player=player,
                        defaults={"role": role, "jersey_number": adata["jersey"]},
                    )
                listed_players = [p for p, _ in listed_players]

            if tdata["is_seed"]:
                seed_counter += 1
                sn = seed_counter
            else:
                sn = None

            cp, created_cp = CategoryPlayer.objects.get_or_create(
                category=category,
                team=team,
                defaults={
                    "player": None,
                    "payment_status": "approved",
                    "is_seed": tdata["is_seed"],
                    "seed_number": sn,
                    "group_name": tdata.get("group"),
                },
            )
            if not created_cp:
                cp.payment_status = "approved"
                cp.is_seed = tdata["is_seed"]
                cp.seed_number = sn
                if tdata.get("group"):
                    cp.group_name = tdata.get("group")
                cp.save(update_fields=["payment_status", "is_seed", "seed_number", "group_name"])

            if listed_players:
                cp.roster.set(listed_players)
            else:
                cp.roster.set(team.members.all())

            enrolled_count += 1

        if enrolled_count >= 2:
            affected_categories.append(category)
        else:
            warnings_list.append(f"Categoria '{cat_name}' possui menos de 2 equipes inscritas; confrontos não foram gerados.")

    generated_msgs = []
    for cat in affected_categories:
        if mode == "ranking":
            if Match.objects.filter(category=cat, status="completed").exists():
                warnings_list.append(f"Categoria '{cat.name}' ignorada para sorteio: já possui jogos finalizados.")
                continue
            if getattr(tournament, "is_two_phase", False):
                ok, msg = generate_two_phase_group_stage(cat, reset_existing=True)
            else:
                ok, msg = generate_team_round_robin(cat, reset_existing=True)
            if ok:
                generated_msgs.append(msg)
            else:
                warnings_list.append(msg)
        else:
            ok, msg = generate_team_knockout_bracket(cat, reset_existing=True)
            if ok:
                generated_msgs.append(msg)
            else:
                warnings_list.append(msg)

    if pending_emails:
        transaction.on_commit(lambda payloads=list(pending_emails): _send_emails_in_background(payloads))

    summary = (
        f"Importação de {sheet_label.lower()} concluída: {reused_teams} {entity_plural} reaproveitada(s), "
        f"{created_teams} criada(s), {linked_athletes} atleta(s) processado(s)."
    )
    if generated_msgs:
        summary += " " + " | ".join(generated_msgs)
    return True, summary, warnings_list


@transaction.atomic
def import_team_history_from_workbook(request, tournament, history_file):
    """
    Importa histórico de jogos coletivos a partir da aba 'Equipes' de planilha_historico.xlsx.
    Colunas: Equipe A | Equipe B | Placar A | Placar B | Pênaltis A | Pênaltis B | Categoria | Rodada | Status
    """
    wb = openpyxl.load_workbook(history_file)
    sheet = pick_workbook_sheet(wb, is_team_based=True)
    if sheet is None:
        return False, "A aba 'Equipes' não foi encontrada na planilha de histórico.", []

    headers = {}
    matches_imported = 0
    warnings_list = []

    def _to_int(val):
        if val is None:
            return None
        s = str(val).strip()
        if not s or s.lower() == "nan":
            return None
        try:
            return int(float(s))
        except ValueError:
            return None

    for row in sheet.iter_rows(values_only=True):
        if not row or not any(row):
            continue

        if not headers:
            temp = {}
            for idx, val in enumerate(row):
                nval = _norm(val)
                if nval in {"equipe a", "time a"}:
                    temp["eq_a"] = idx
                elif nval in {"equipe b", "time b"}:
                    temp["eq_b"] = idx
                elif nval in {"placar a", "gols a", "pontos a", "sets a"}:
                    temp["sc_a"] = idx
                elif nval in {"placar b", "gols b", "pontos b", "sets b"}:
                    temp["sc_b"] = idx
                elif "penaltis a" in nval or "penalti a" in nval:
                    temp["pen_a"] = idx
                elif "penaltis b" in nval or "penalti b" in nval:
                    temp["pen_b"] = idx
                elif nval in {"categoria", "cat"}:
                    temp["cat"] = idx
                elif nval in {"rodada", "round"}:
                    temp["round"] = idx
                elif nval == "status":
                    temp["status"] = idx
            if "eq_a" in temp and "eq_b" in temp:
                headers = temp
            continue

        def _val(key):
            idx = headers.get(key)
            if idx is None or len(row) <= idx:
                return None
            return row[idx]

        name_a = str(_val("eq_a") or "").strip()
        name_b = str(_val("eq_b") or "").strip()
        if not name_a or not name_b or name_a.lower() == "nan" or name_b.lower() == "nan":
            continue

        team_a = Team.objects.filter(club=tournament.club, name__iexact=name_a).first()
        team_b = Team.objects.filter(club=tournament.club, name__iexact=name_b).first()
        if not team_a or not team_b:
            missing = [n for n, t in ((name_a, team_a), (name_b, team_b)) if not t]
            warnings_list.append(f"Partida '{name_a} vs {name_b}' ignorada: equipe(s) não cadastrada(s) no clube ({', '.join(missing)}).")
            continue

        cat_name = str(_val("cat") or "").strip() or "Geral"
        category, _ = Category.objects.get_or_create(tournament=tournament, modality="equipes", name=cat_name)
        CategoryPlayer.objects.get_or_create(category=category, team=team_a, defaults={"player": None, "payment_status": "approved"})
        CategoryPlayer.objects.get_or_create(category=category, team=team_b, defaults={"player": None, "payment_status": "approved"})

        round_num = _to_int(_val("round")) or 1
        sc_a = _to_int(_val("sc_a"))
        sc_b = _to_int(_val("sc_b"))
        pen_a = _to_int(_val("pen_a"))
        pen_b = _to_int(_val("pen_b"))

        status_raw = _norm(_val("status"))
        if "cancel" in status_raw or "nao ocorreu" in status_raw:
            m_status = "cancelled"
        elif "pend" in status_raw:
            m_status = "pending"
        else:
            m_status = "completed" if (sc_a is not None and sc_b is not None) else "pending"

        match_kwargs = {
            "category": category,
            "tournament": tournament,
            "round_number": round_num,
            "phase": f"Rodada {round_num}",
            "team_a": team_a,
            "team_b": team_b,
            "status": m_status,
        }
        if m_status == "completed":
            if tournament.is_direct_score:
                match_kwargs["score_a"] = sc_a
                match_kwargs["score_b"] = sc_b
                match_kwargs["penalties_a"] = pen_a
                match_kwargs["penalties_b"] = pen_b
            else:
                match_kwargs["sets_a"] = sc_a
                match_kwargs["sets_b"] = sc_b

        Match.objects.create(**match_kwargs)
        matches_imported += 1

    if not headers:
        return False, "Colunas 'Equipe A' e 'Equipe B' não encontradas na aba 'Equipes' do histórico.", []

    return True, f"Histórico coletivo importado: {matches_imported} partida(s) processada(s) e classificação atualizada.", warnings_list


def _phase_name(round_num, total_rounds):
    rounds_left = total_rounds - round_num
    if rounds_left == 0:
        return "Final"
    if rounds_left == 1:
        return "Semifinal"
    if rounds_left == 2:
        return "Quartas de Final"
    if rounds_left == 3:
        return "Oitavas de Final"
    return f"{round_num}ª Rodada"


def _seed_order(n):
    if n == 1:
        return [1]
    half = _seed_order(n // 2)
    res = []
    for s in half:
        res.append(s)
        res.append(n - s + 1)
    return res


@transaction.atomic
def generate_team_knockout_bracket(category, reset_existing=True):
    """
    Gera chaveamento eliminatório (mata-mata) para equipes inscritas (payment_status='approved')
    em uma Category de torneio coletivo.
    """
    entries = list(
        CategoryPlayer.objects.filter(
            category=category,
            team__isnull=False,
            payment_status='approved'
        ).select_related('team').order_by('seed_number', 'id')
    )
    teams = [e.team for e in entries]
    entity_lbl = "duplas" if category.modality == "duplas" else "equipes"
    if len(teams) < 2:
        return False, f"Categoria '{category.name}' precisa de pelo menos 2 {entity_lbl} confirmadas."

    seeds = [e.team for e in entries if e.is_seed]
    unseeded = [t for t in teams if t not in seeds]
    random.shuffle(unseeded)

    bracket_size = 2 ** math.ceil(math.log2(max(2, len(teams))))
    padded = seeds + unseeded
    while len(padded) < bracket_size:
        padded.append(None)

    seed_pattern = _seed_order(bracket_size)
    slots = [padded[rank - 1] for rank in seed_pattern]

    if reset_existing:
        Match.objects.filter(category=category, tournament=category.tournament).delete()

    num_rounds = int(math.log2(bracket_size))

    def build_tree(round_num, max_rounds, match_pos, next_m):
        m = Match.objects.create(
            tournament=category.tournament,
            category=category,
            round_number=round_num,
            phase=_phase_name(round_num, max_rounds),
            next_match=next_m,
            position_in_bracket=match_pos,
            status='pending',
        )
        if round_num > 1:
            build_tree(round_num - 1, max_rounds, match_pos * 2 - 1, m)
            build_tree(round_num - 1, max_rounds, match_pos * 2, m)
        return m

    build_tree(num_rounds, num_rounds, 1, None)

    r1_matches = list(
        Match.objects.filter(
            tournament=category.tournament,
            category=category,
            round_number=1
        ).order_by('position_in_bracket')
    )

    for i, match in enumerate(r1_matches):
        t1 = slots[i * 2]
        t2 = slots[i * 2 + 1]
        match.team_a = t1
        match.team_b = t2

        if not t1 or not t2:
            if not t1 and not t2:
                match.status = 'cancelled'
            else:
                match.status = 'completed'
                match.winner_team = t1 if t1 else t2
                match.is_bye = True
                if match.next_match:
                    nm = match.next_match
                    if match.position_in_bracket % 2 != 0:
                        nm.team_a = match.winner_team
                    else:
                        nm.team_b = match.winner_team
                    nm.save()
        match.save()

    return True, f"Chave gerada para '{category.name}' com {len(teams)} {entity_lbl} ({num_rounds} fases)."


@transaction.atomic
def generate_team_round_robin(category, reset_existing=True):
    """
    Gera tabela todos-contra-todos (sistema de Berger) para equipes inscritas
    em uma Category de torneio sazonal/liga coletivo.
    """
    entries = list(
        CategoryPlayer.objects.filter(
            category=category,
            team__isnull=False,
            payment_status='approved'
        ).select_related('team').order_by('id')
    )
    teams = [e.team for e in entries]
    entity_lbl = "duplas" if category.modality == "duplas" else "equipes"
    if len(teams) < 2:
        return False, f"Categoria '{category.name}' precisa de pelo menos 2 {entity_lbl} confirmadas."

    if reset_existing:
        Match.objects.filter(category=category, tournament=category.tournament).delete()

    rotation = list(teams)
    if len(rotation) % 2 != 0:
        rotation.append(None)  # Folga

    num_rounds = len(rotation) - 1
    half = len(rotation) // 2
    created_count = 0

    for round_idx in range(1, num_rounds + 1):
        for i in range(half):
            t_a = rotation[i]
            t_b = rotation[len(rotation) - 1 - i]
            if t_a is None or t_b is None:
                continue
            if round_idx % 2 == 0 and i == 0:
                t_a, t_b = t_b, t_a
            Match.objects.create(
                tournament=category.tournament,
                category=category,
                round_number=round_idx,
                phase=f"Rodada {round_idx}",
                team_a=t_a,
                team_b=t_b,
                status='pending',
            )
            created_count += 1
        rotation = [rotation[0]] + [rotation[-1]] + rotation[1:-1]

    return True, f"Rodadas geradas para '{category.name}' ({len(teams)} {entity_lbl}): {created_count} partidas em {num_rounds} rodadas."


@transaction.atomic
def generate_individual_knockout_bracket(category, reset_existing=True):
    """
    Gera chaveamento eliminatório (mata-mata) para atletas individuais (Simples)
    inscritos em uma Category (payment_status='approved'), respeitando cabeças de chave.
    """
    entries = list(
        CategoryPlayer.objects.filter(
            category=category,
            player__isnull=False,
            payment_status='approved',
        )
        .exclude(player__name__icontains='bye')
        .exclude(player__name__icontains='folga')
        .select_related('player')
        .order_by('seed_number', 'id')
    )
    players = [e.player for e in entries]
    if len(players) < 2:
        return False, f"Categoria '{category.name}' precisa de pelo menos 2 atletas confirmados."

    seeds = [e.player for e in entries if e.is_seed]
    unseeded = [p for p in players if p not in seeds]
    random.shuffle(unseeded)

    bracket_size = 2 ** math.ceil(math.log2(max(2, len(players))))
    padded = seeds + unseeded
    while len(padded) < bracket_size:
        padded.append(None)

    seed_pattern = _seed_order(bracket_size)
    slots = [padded[rank - 1] for rank in seed_pattern]

    if reset_existing:
        Match.objects.filter(category=category, tournament=category.tournament).delete()

    num_rounds = int(math.log2(bracket_size))

    def build_tree(round_num, max_rounds, match_pos, next_m):
        m = Match.objects.create(
            tournament=category.tournament,
            category=category,
            round_number=round_num,
            phase=_phase_name(round_num, max_rounds),
            next_match=next_m,
            position_in_bracket=match_pos,
            status='pending',
        )
        if round_num > 1:
            build_tree(round_num - 1, max_rounds, match_pos * 2 - 1, m)
            build_tree(round_num - 1, max_rounds, match_pos * 2, m)
        return m

    build_tree(num_rounds, num_rounds, 1, None)

    r1_matches = list(
        Match.objects.filter(
            tournament=category.tournament,
            category=category,
            round_number=1,
        ).order_by('position_in_bracket')
    )

    for i, match in enumerate(r1_matches):
        p1 = slots[i * 2]
        p2 = slots[i * 2 + 1]
        match.player_a = p1
        match.player_b = p2

        if not p1 or not p2:
            if not p1 and not p2:
                match.status = 'cancelled'
            else:
                match.status = 'completed'
                match.winner = p1 if p1 else p2
                match.is_bye = True
                if match.next_match:
                    nm = match.next_match
                    if match.position_in_bracket % 2 != 0:
                        nm.player_a = match.winner
                    else:
                        nm.player_b = match.winner
                    nm.save()
        match.save()

    return True, f"Chave individual gerada para '{category.name}' com {len(players)} atletas ({num_rounds} fases)."


@transaction.atomic
def generate_individual_round_robin(category, reset_existing=True):
    """
    Gera tabela todos-contra-todos (sistema de Berger) para atletas individuais (Simples)
    inscritos em uma Category de torneio sazonal/ranking.
    """
    entries = list(
        CategoryPlayer.objects.filter(
            category=category,
            player__isnull=False,
            payment_status='approved',
        )
        .exclude(player__name__icontains='bye')
        .exclude(player__name__icontains='folga')
        .select_related('player')
        .order_by('id')
    )
    players = [e.player for e in entries]
    if len(players) < 2:
        return False, f"Categoria '{category.name}' precisa de pelo menos 2 atletas confirmados."

    if reset_existing:
        Match.objects.filter(category=category, tournament=category.tournament).delete()

    rotation = list(players)
    random.shuffle(rotation)
    if len(rotation) % 2 != 0:
        rotation.append(None)

    num_rounds = len(rotation) - 1
    half = len(rotation) // 2
    created_count = 0

    for round_idx in range(1, num_rounds + 1):
        for i in range(half):
            p_a = rotation[i]
            p_b = rotation[len(rotation) - 1 - i]
            if p_a is None or p_b is None:
                continue
            if round_idx % 2 == 0 and i == 0:
                p_a, p_b = p_b, p_a
            Match.objects.create(
                tournament=category.tournament,
                category=category,
                round_number=round_idx,
                phase=f"Rodada {round_idx}",
                player_a=p_a,
                player_b=p_b,
                status='pending',
            )
            created_count += 1
        rotation = [rotation[0]] + [rotation[-1]] + rotation[1:-1]

    return True, f"Rodadas geradas para '{category.name}' ({len(players)} atletas): {created_count} partidas em {num_rounds} rodadas."


def generate_category_draw(category, reset_existing=True, skip_if_started=True):
    """
    Dispatcher unificado para gerar chaveamento (Eliminatório) ou rodadas/1ª fase (Sazonal)
    para qualquer categoria (Simples, Duplas ou Equipes), a partir dos inscritos já cadastrados.
    """
    tournament = category.tournament
    if skip_if_started and Match.objects.filter(category=category, status='completed', is_bye=False).exists():
        return False, f"Categoria '{category.name}' ignorada: já possui jogos finalizados."

    uses_team = (
        category.modality in ('duplas', 'equipes')
        or category.players.filter(team__isnull=False, payment_status='approved').exists()
        or (getattr(tournament, 'is_team_based', False) and category.modality != 'simples')
    )

    if tournament.tournament_type == 'knockout':
        if uses_team:
            return generate_team_knockout_bracket(category, reset_existing=reset_existing)
        return generate_individual_knockout_bracket(category, reset_existing=reset_existing)

    # Torneio Sazonal / Ranking
    if tournament.is_two_phase:
        return generate_two_phase_group_stage(category, reset_existing=reset_existing)
    if uses_team:
        return generate_team_round_robin(category, reset_existing=reset_existing)
    return generate_individual_round_robin(category, reset_existing=reset_existing)


def _group_labels(num_groups):
    return [chr(65 + i) if i < 26 else f"G{i + 1}" for i in range(num_groups)]


@transaction.atomic
def assign_groups_for_category(category, force_redraw=False):
    """
    Distribui participantes (equipes ou atletas) nos grupos da 1ª fase de forma equilibrada.
    - Preserva grupos definidos manualmente (ex: coluna 'Grupo' na planilha) quando force_redraw=False.
    - Espalha cabeças de chave (is_seed=True) em grupos distintos.
    """
    tournament = category.tournament
    is_team = getattr(tournament, "is_team_based", False) or category.players.filter(team__isnull=False).exists()

    qs = CategoryPlayer.objects.filter(category=category, payment_status="approved")
    if is_team:
        qs = qs.filter(team__isnull=False).select_related("team")
    else:
        qs = qs.filter(player__isnull=False).exclude(
            player__name__icontains="bye"
        ).exclude(
            player__name__icontains="folga"
        ).select_related("player")

    entries = list(qs.order_by("seed_number", "id"))
    if len(entries) < 2:
        return False, OrderedDict(), f"Categoria '{category.name}' precisa de pelo menos 2 participantes confirmados."

    if not tournament.use_groups:
        for e in entries:
            if e.group_name is not None:
                e.group_name = None
                e.save(update_fields=["group_name"])
        return True, OrderedDict([("Único", entries)]), ""

    ng = max(2, int(tournament.num_groups or 2))
    if len(entries) < ng * 2:
        return (
            False,
            OrderedDict(),
            f"Categoria '{category.name}' possui apenas {len(entries)} inscrito(s) para {ng} grupos (mínimo de 2 por grupo = {ng * 2}).",
        )

    labels = _group_labels(ng)
    groups = OrderedDict((lbl, []) for lbl in labels)
    unassigned = []

    for e in entries:
        lbl = _normalize_group_label(e.group_name) if not force_redraw else None
        if lbl in groups:
            groups[lbl].append(e)
        else:
            unassigned.append(e)

    seeds = [e for e in unassigned if e.is_seed]
    others = [e for e in unassigned if not e.is_seed]
    random.shuffle(others)

    # Espalha cabeças de chave nos grupos com menos cabeças de chave / menos participantes
    for s in seeds:
        target = min(
            labels,
            key=lambda lbl: (sum(1 for x in groups[lbl] if x.is_seed), len(groups[lbl]), lbl),
        )
        groups[target].append(s)

    # Distribui os demais equilibrando o tamanho dos grupos
    for o in others:
        target = min(labels, key=lambda lbl: (len(groups[lbl]), lbl))
        groups[target].append(o)

    for lbl, grp_entries in groups.items():
        for e in grp_entries:
            if e.group_name != lbl:
                e.group_name = lbl
                e.save(update_fields=["group_name"])

    return True, groups, ""


@transaction.atomic
def generate_two_phase_group_stage(category, reset_existing=True, force_redraw_groups=False):
    """
    Gera toda a 1ª Fase (Grupos ou Grupo Único, Turno Único ou Turno e Returno)
    para torneios sazonais de Duas Fases (suporta Equipes e Individuais).
    """
    tournament = category.tournament
    val = tournament.validate_two_phase_config()
    if not val["valid"]:
        return False, f"Configuração de Duas Fases inválida: {val['message']}"

    ok_g, groups, err_g = assign_groups_for_category(category, force_redraw=force_redraw_groups)
    if not ok_g:
        return False, err_g

    all_entries = [e for grp_list in groups.values() for e in grp_list]
    ko_size = int(tournament.knockout_stage_size or 8)
    if len(all_entries) < ko_size:
        return (
            False,
            f"Categoria '{category.name}' possui {len(all_entries)} participante(s), insuficiente para classificar {ko_size} para a 2ª fase mata-mata.",
        )

    if tournament.use_groups:
        qpg = int(tournament.qualifiers_per_group or 2)
        for lbl, grp_list in groups.items():
            if len(grp_list) < qpg:
                return (
                    False,
                    f"Grupo {lbl} possui apenas {len(grp_list)} participante(s), menor que os {qpg} classificados diretos configurados.",
                )
        if tournament.include_best_wildcards and val["missing"] > 0:
            eligible_wild_groups = sum(1 for grp_list in groups.values() if len(grp_list) >= qpg + 1)
            if eligible_wild_groups < val["missing"]:
                return (
                    False,
                    f"Apenas {eligible_wild_groups} grupo(s) possuem {qpg + 1}º colocado, insuficiente para preencher {val['missing']} vaga(s) de repescagem.",
                )

    if reset_existing:
        Match.objects.filter(category=category, tournament=tournament).delete()

    is_team = (category.modality == "equipes") or (getattr(tournament, "is_team_based", False) and category.modality not in ("simples", "duplas")) or any(e.team_id for e in all_entries)
    turns = int(tournament.group_stage_turns or 1)
    created_count = 0
    max_rounds = 0

    for grp_label, grp_entries in groups.items():
        participants = list(grp_entries)
        rotation = list(participants)
        if len(rotation) % 2 != 0:
            rotation.append(None)

        base_rounds = len(rotation) - 1
        half = len(rotation) // 2
        turn1_pairs = []

        for r_idx in range(1, base_rounds + 1):
            round_pairs = []
            for i in range(half):
                e_a = rotation[i]
                e_b = rotation[len(rotation) - 1 - i]
                if e_a is None or e_b is None:
                    continue
                if r_idx % 2 == 0 and i == 0:
                    e_a, e_b = e_b, e_a
                round_pairs.append((e_a, e_b))
            turn1_pairs.append((r_idx, round_pairs))
            rotation = [rotation[0]] + [rotation[-1]] + rotation[1:-1]

        effective_grp = grp_label if tournament.use_groups else None

        # 1º Turno
        for r_idx, round_pairs in turn1_pairs:
            phase_label = f"Grupo {grp_label} — Rodada {r_idx}" if effective_grp else f"Rodada {r_idx}"
            for e_a, e_b in round_pairs:
                Match.objects.create(
                    tournament=tournament,
                    category=category,
                    stage="group",
                    group_name=effective_grp,
                    round_number=r_idx,
                    phase=phase_label,
                    team_a=e_a.team if is_team else None,
                    team_b=e_b.team if is_team else None,
                    player_a=None if is_team else e_a.player,
                    player_a2=None if is_team else e_a.partner,
                    player_b=None if is_team else e_b.player,
                    player_b2=None if is_team else e_b.partner,
                    status="pending",
                )
                created_count += 1
            if r_idx > max_rounds:
                max_rounds = r_idx

        # 2º Turno (Returno com mandos invertidos)
        if turns == 2:
            for r_idx, round_pairs in turn1_pairs:
                ret_round = base_rounds + r_idx
                phase_label = (
                    f"Grupo {grp_label} — Returno (Rodada {ret_round})"
                    if effective_grp
                    else f"Returno — Rodada {ret_round}"
                )
                for e_a, e_b in round_pairs:
                    Match.objects.create(
                        tournament=tournament,
                        category=category,
                        stage="group",
                        group_name=effective_grp,
                        round_number=ret_round,
                        phase=phase_label,
                        team_a=e_b.team if is_team else None,
                        team_b=e_a.team if is_team else None,
                        player_a=None if is_team else e_b.player,
                        player_a2=None if is_team else e_b.partner,
                        player_b=None if is_team else e_a.player,
                        player_b2=None if is_team else e_a.partner,
                        status="pending",
                    )
                    created_count += 1
                if ret_round > max_rounds:
                    max_rounds = ret_round

    grp_txt = f"{len(groups)} grupo(s)" if tournament.use_groups else "grupo único"
    turn_txt = "Turno e Returno" if turns == 2 else "Turno Único"
    return (
        True,
        f"1ª Fase gerada para '{category.name}' ({grp_txt}, {turn_txt}): {created_count} jogos em {max_rounds} rodadas.",
    )


def _entity_id_of(cp):
    return cp.team_id if cp.team_id else cp.player_id


def _ppg(cp):
    return (cp.points / cp.matches_played) if cp.matches_played else 0.0


def rank_group_standings(category):
    """
    Calcula a classificação oficial da 1ª fase (por grupo ou grupo único),
    determinando classificados diretos, tabela de melhores colocados (repescagem)
    e lista ordenada de classificados para a 2ª fase mata-mata.
    """
    tournament = category.tournament
    is_team = getattr(tournament, "is_team_based", False) or category.players.filter(team__isnull=False).exists()

    qs = CategoryPlayer.objects.filter(category=category, payment_status="approved")
    if is_team:
        qs = qs.filter(team__isnull=False).select_related("team")
    else:
        qs = qs.filter(player__isnull=False).exclude(
            player__name__icontains="bye"
        ).exclude(
            player__name__icontains="folga"
        ).select_related("player")

    entries = list(qs)
    completed_group_matches = list(
        Match.objects.filter(category=category, stage="group", status="completed")
    )

    # Mapa de confronto direto: h2h[(id1, id2)] = pontos somados por id1 contra id2
    h2h = {}
    pts_win = tournament.points_team_win if tournament.points_team_win is not None else 3
    pts_draw = tournament.points_team_draw if tournament.points_team_draw is not None else 1
    for m in completed_group_matches:
        ea = m.team_a_id if is_team else m.player_a_id
        eb = m.team_b_id if is_team else m.player_b_id
        if not ea or not eb:
            continue
        w = m.winner_team_id if is_team else m.winner_id
        if w == ea:
            h2h[(ea, eb)] = h2h.get((ea, eb), 0) + pts_win
        elif w == eb:
            h2h[(eb, ea)] = h2h.get((eb, ea), 0) + pts_win
        else:
            h2h[(ea, eb)] = h2h.get((ea, eb), 0) + pts_draw
            h2h[(eb, ea)] = h2h.get((eb, ea), 0) + pts_draw

    def _sort_group(grp_entries):
        def _base_key(cp):
            return (
                -(cp.points or 0),
                -(cp.wins or 0),
                -(cp.goal_difference),
                -(cp.goals_for or 0),
                (cp.participant_name or "").lower(),
                cp.id,
            )

        ordered = sorted(grp_entries, key=_base_key)
        # Refina empate exato de 2 participantes adjacentes via confronto direto
        i = 0
        while i < len(ordered) - 1:
            a, b = ordered[i], ordered[i + 1]
            same_stats = (
                a.points == b.points
                and a.wins == b.wins
                and a.goal_difference == b.goal_difference
                and a.goals_for == b.goals_for
            )
            if same_stats:
                ea, eb = _entity_id_of(a), _entity_id_of(b)
                if h2h.get((eb, ea), 0) > h2h.get((ea, eb), 0):
                    ordered[i], ordered[i + 1] = b, a
            i += 1
        return ordered

    grouped_raw = OrderedDict()
    if tournament.use_groups:
        labels_present = sorted({e.group_name or "A" for e in entries})
        for lbl in labels_present:
            grouped_raw[lbl] = []
        for e in entries:
            grouped_raw[e.group_name or "A"].append(e)
    else:
        grouped_raw["Único"] = entries

    ko_size = int(tournament.knockout_stage_size or 8)
    qpg = int(tournament.qualifiers_per_group or 2) if tournament.use_groups else ko_size
    val = tournament.validate_two_phase_config()
    wc_needed = val["missing"] if (tournament.use_groups and tournament.include_best_wildcards and val["missing"] > 0) else 0

    ranked_groups = OrderedDict()
    direct_qualifiers = []
    wildcard_candidates = []

    for lbl, grp_list in grouped_raw.items():
        ordered = _sort_group(grp_list)
        rows = []
        for idx, cp in enumerate(ordered, start=1):
            row = {
                "cp": cp,
                "rank": idx,
                "group": lbl,
                "ppg": _ppg(cp),
                "status": "direct" if idx <= qpg else "eliminated",
            }
            rows.append(row)
            if idx <= qpg:
                direct_qualifiers.append(row)
            elif tournament.use_groups and idx == qpg + 1:
                wildcard_candidates.append(row)
        ranked_groups[lbl] = rows

    # Ordena melhores (qpg + 1)º colocados por aproveitamento (PPG) -> Pontos -> Vitórias -> Saldo -> GP
    wildcard_candidates.sort(
        key=lambda r: (
            -round(r["ppg"], 6),
            -(r["cp"].points or 0),
            -(r["cp"].wins or 0),
            -(r["cp"].goal_difference),
            -(r["cp"].goals_for or 0),
            (r["cp"].participant_name or "").lower(),
        )
    )

    selected_wildcards = []
    if wc_needed > 0:
        for idx, r in enumerate(wildcard_candidates):
            if idx < wc_needed:
                r["status"] = "wildcard"
                selected_wildcards.append(r)

    # Ordena classificados para seeding olímpico: 1ºs colocados > 2ºs > ... > wildcards; dentro do tier por campanha
    all_qualifiers = list(direct_qualifiers) + list(selected_wildcards)
    all_qualifiers.sort(
        key=lambda r: (
            1 if r["status"] == "wildcard" else 0,
            r["rank"],
            -round(r["ppg"], 6),
            -(r["cp"].points or 0),
            -(r["cp"].wins or 0),
            -(r["cp"].goal_difference),
            -(r["cp"].goals_for or 0),
            (r["cp"].participant_name or "").lower(),
        )
    )

    return {
        "groups": ranked_groups,
        "wildcards_table": wildcard_candidates if wc_needed > 0 else [],
        "wildcard_rank": qpg + 1,
        "wildcard_needed": wc_needed,
        "qualifiers": all_qualifiers,
        "is_team": is_team,
    }


def _avoid_same_group_r1_pairs(slots):
    """
    Recebe lista `slots` (len = ko_size, em pares [0,1], [2,3], ...) de dicts de classificados.
    Se algum confronto da 1ª rodada do mata-mata colocar dois times do mesmo grupo,
    tenta trocar o adversário (posição ímpar do par) com outro par sem criar novo conflito.
    """
    n_pairs = len(slots) // 2
    for i in range(n_pairs):
        a = slots[i * 2]
        b = slots[i * 2 + 1]
        if not a or not b or not a.get("group") or a["group"] != b.get("group"):
            continue
        for j in range(n_pairs):
            if j == i:
                continue
            a2 = slots[j * 2]
            b2 = slots[j * 2 + 1]
            if not a2 or not b2:
                continue
            if a["group"] != b2.get("group") and a2.get("group") != b["group"]:
                slots[i * 2 + 1], slots[j * 2 + 1] = b2, b
                break
    return slots


@transaction.atomic
def generate_second_phase_knockout(category, reset_existing=True, require_group_complete=True):
    """
    Gera a 2ª Fase (Mata-Mata) de um torneio sazonal de Duas Fases com base
    na classificação oficial da 1ª Fase. Suporta Jogo Único e Ida e Volta.
    """
    tournament = category.tournament
    if not getattr(tournament, "is_two_phase", False):
        return False, "Este torneio não está configurado como 'Duas Fases'."

    val = tournament.validate_two_phase_config()
    if not val["valid"]:
        return False, f"Configuração inválida: {val['message']}"

    group_matches = Match.objects.filter(category=category, stage="group").exclude(status="cancelled")
    total_g = group_matches.count()
    completed_g = group_matches.filter(status="completed").count()
    if total_g == 0:
        return False, f"Categoria '{category.name}' ainda não possui jogos da 1ª fase."
    if require_group_complete and completed_g < total_g:
        return (
            False,
            f"1ª fase da categoria '{category.name}' ainda não terminou ({completed_g}/{total_g} jogos concluídos).",
        )

    category.recalculate_points()
    standings = rank_group_standings(category)
    qualifiers = standings["qualifiers"]
    is_team = standings["is_team"]
    ko_size = int(tournament.knockout_stage_size or 8)

    if len(qualifiers) < 2:
        return False, f"Classificados insuficientes ({len(qualifiers)}) para gerar a 2ª fase."

    # Garante potência de 2 exata (4, 8 ou 16)
    bracket_size = ko_size if len(qualifiers) <= ko_size else (2 ** math.ceil(math.log2(len(qualifiers))))
    padded = list(qualifiers[:bracket_size])
    while len(padded) < bracket_size:
        padded.append(None)

    seed_pattern = _seed_order(bracket_size)
    slots = [padded[rank - 1] for rank in seed_pattern]
    if tournament.use_groups:
        slots = _avoid_same_group_r1_pairs(slots)

    if reset_existing:
        Match.objects.filter(category=category, tournament=tournament, stage="knockout").delete()

    num_rounds = int(math.log2(bracket_size))
    is_two_legs = int(tournament.knockout_legs or 1) == 2
    final_single = bool(tournament.knockout_final_single_leg)

    def _round_uses_two_legs(r_num):
        if not is_two_legs:
            return False
        if r_num == num_rounds and final_single:
            return False
        return True

    def build_ko_tree(r_num, match_pos, next_m):
        base_phase = _phase_name(r_num, num_rounds)
        two_legs = _round_uses_two_legs(r_num)
        leg1 = Match.objects.create(
            tournament=tournament,
            category=category,
            stage="knockout",
            round_number=r_num,
            phase=f"{base_phase} (Ida)" if two_legs else base_phase,
            next_match=next_m,
            position_in_bracket=match_pos,
            leg=1 if two_legs else None,
            status="pending",
        )
        if two_legs:
            Match.objects.create(
                tournament=tournament,
                category=category,
                stage="knockout",
                round_number=r_num,
                phase=f"{base_phase} (Volta)",
                next_match=next_m,
                position_in_bracket=match_pos,
                leg=2,
                tie_match=leg1,
                status="pending",
            )
        if r_num > 1:
            build_ko_tree(r_num - 1, match_pos * 2 - 1, leg1)
            build_ko_tree(r_num - 1, match_pos * 2, leg1)
        return leg1

    build_ko_tree(num_rounds, 1, None)

    r1_uses_two_legs = _round_uses_two_legs(1)
    r1_primary = list(
        Match.objects.filter(
            tournament=tournament,
            category=category,
            stage="knockout",
            round_number=1,
        ).exclude(leg=2).order_by("position_in_bracket")
    )

    for i, m1 in enumerate(r1_primary):
        q1 = slots[i * 2]      # Melhor campanha (seed mais alto)
        q2 = slots[i * 2 + 1]  # Adversário
        ent1 = (q1["cp"].team if is_team else q1["cp"].player) if q1 else None
        ent2 = (q2["cp"].team if is_team else q2["cp"].player) if q2 else None
        p1_partner = (q1["cp"].partner if (q1 and not is_team) else None)
        p2_partner = (q2["cp"].partner if (q2 and not is_team) else None)

        if r1_uses_two_legs:
            # Em Ida e Volta, melhor campanha (ent1) decide o jogo de Volta em casa!
            m2 = m1.paired_leg.first()
            if is_team:
                m1.team_a, m1.team_b = ent2, ent1
            else:
                m1.player_a, m1.player_a2 = ent2, p2_partner
                m1.player_b, m1.player_b2 = ent1, p1_partner
            m1.save()
            if m2:
                if is_team:
                    m2.team_a, m2.team_b = ent1, ent2
                else:
                    m2.player_a, m2.player_a2 = ent1, p1_partner
                    m2.player_b, m2.player_b2 = ent2, p2_partner
                m2.save()
        else:
            if is_team:
                m1.team_a, m1.team_b = ent1, ent2
            else:
                m1.player_a, m1.player_a2 = ent1, p1_partner
                m1.player_b, m1.player_b2 = ent2, p2_partner

            if not ent1 or not ent2:
                if not ent1 and not ent2:
                    m1.status = "cancelled"
                else:
                    winner_ent = ent1 if ent1 else ent2
                    winner_p2 = p1_partner if ent1 else p2_partner
                    m1.status = "completed"
                    m1.is_bye = True
                    if is_team:
                        m1.winner_team = winner_ent
                    else:
                        m1.winner = winner_ent
                        m1.winner_2 = winner_p2
            m1.save()

    legs_txt = "Ida e Volta" if is_two_legs else "Jogo Único"
    return (
        True,
        f"2ª Fase (Mata-Mata — {legs_txt}) gerada para '{category.name}' com {len(qualifiers)} classificados ({num_rounds} fases)!",
    )


def check_and_generate_second_phase(category, auto=True, force=False):
    """
    Verifica se a 1ª fase terminou e dispara a geração da 2ª fase (Mata-Mata).
    - auto=True: não sobrescreve se a 2ª fase já existir; retorna silenciosamente se ainda faltam jogos.
    - force=True: chamado pelo Admin para gerar ou regerar manualmente a 2ª fase.
    """
    tournament = category.tournament
    if not getattr(tournament, "is_two_phase", False):
        return False, "Torneio não é de Duas Fases."

    if auto and not force and Match.objects.filter(category=category, stage="knockout").exists():
        return False, "2ª fase já gerada."

    group_matches = Match.objects.filter(category=category, stage="group").exclude(status="cancelled")
    total_g = group_matches.count()
    if total_g == 0:
        return False, "Nenhum jogo da 1ª fase encontrado."

    completed_g = group_matches.filter(status="completed").count()
    if completed_g < total_g:
        return False, f"Faltam {total_g - completed_g} jogo(s) da 1ª fase para concluir."

    return generate_second_phase_knockout(category, reset_existing=True, require_group_complete=True)


@transaction.atomic
def generate_doubles_knockout_bracket(category, reset_existing=True):
    """Gera chave eliminatória para uma Category de Duplas (modality='duplas')."""
    entries = list(
        CategoryPlayer.objects.filter(
            category=category,
            player__isnull=False,
            payment_status="approved",
        ).select_related("player", "partner").order_by("seed_number", "id")
    )
    if len(entries) < 2:
        return False, f"Categoria Duplas '{category.name}' precisa de pelo menos 2 duplas confirmadas."

    seeds = [e for e in entries if e.is_seed]
    unseeded = [e for e in entries if not e.is_seed]
    random.shuffle(unseeded)

    bracket_size = 2 ** math.ceil(math.log2(max(2, len(entries))))
    padded = seeds + unseeded
    while len(padded) < bracket_size:
        padded.append(None)

    seed_pattern = _seed_order(bracket_size)
    slots = [padded[rank - 1] for rank in seed_pattern]

    if reset_existing:
        Match.objects.filter(category=category, tournament=category.tournament).delete()

    num_rounds = int(math.log2(bracket_size))

    def build_tree(round_num, max_rounds, match_pos, next_m):
        m = Match.objects.create(
            tournament=category.tournament,
            category=category,
            stage="knockout",
            round_number=round_num,
            phase=_phase_name(round_num, max_rounds),
            next_match=next_m,
            position_in_bracket=match_pos,
            status="pending",
        )
        if round_num > 1:
            build_tree(round_num - 1, max_rounds, match_pos * 2 - 1, m)
            build_tree(round_num - 1, max_rounds, match_pos * 2, m)
        return m

    build_tree(num_rounds, num_rounds, 1, None)

    r1_matches = list(
        Match.objects.filter(
            tournament=category.tournament,
            category=category,
            round_number=1,
        ).order_by("position_in_bracket")
    )

    for i, match in enumerate(r1_matches):
        e1 = slots[i * 2]
        e2 = slots[i * 2 + 1]
        match.player_a = e1.player if e1 else None
        match.player_a2 = e1.partner if e1 else None
        match.player_b = e2.player if e2 else None
        match.player_b2 = e2.partner if e2 else None

        if not e1 or not e2:
            if not e1 and not e2:
                match.status = "cancelled"
            else:
                win_e = e1 if e1 else e2
                match.status = "completed"
                match.winner = win_e.player
                match.winner_2 = win_e.partner
                match.is_bye = True
        match.save()

    return True, f"Chave de Duplas gerada para '{category.name}' com {len(entries)} duplas ({num_rounds} fases)."


@transaction.atomic
def generate_doubles_round_robin(category, reset_existing=True):
    """Gera rodadas todos-contra-todos (sistema de Berger) para uma Category de Duplas."""
    entries = list(
        CategoryPlayer.objects.filter(
            category=category,
            player__isnull=False,
            payment_status="approved",
        ).select_related("player", "partner").order_by("id")
    )
    if len(entries) < 2:
        return False, f"Categoria Duplas '{category.name}' precisa de pelo menos 2 duplas confirmadas."

    if reset_existing:
        Match.objects.filter(category=category, tournament=category.tournament).delete()

    rotation = list(entries)
    if len(rotation) % 2 != 0:
        rotation.append(None)

    num_rounds = len(rotation) - 1
    half = len(rotation) // 2
    created_count = 0

    for round_idx in range(1, num_rounds + 1):
        for i in range(half):
            e_a = rotation[i]
            e_b = rotation[len(rotation) - 1 - i]
            if e_a is None or e_b is None:
                continue
            if round_idx % 2 == 0 and i == 0:
                e_a, e_b = e_b, e_a
            Match.objects.create(
                tournament=category.tournament,
                category=category,
                stage="group",
                round_number=round_idx,
                phase=f"Rodada {round_idx}",
                player_a=e_a.player,
                player_a2=e_a.partner,
                player_b=e_b.player,
                player_b2=e_b.partner,
                status="pending",
            )
            created_count += 1
        rotation = [rotation[0]] + [rotation[-1]] + rotation[1:-1]

    return True, f"Tabela de Duplas gerada para '{category.name}': {created_count} partidas em {num_rounds} rodadas."


@transaction.atomic
def import_doubles_from_workbook(request, tournament, excel_file, mode="ranking", workbook=None):
    """
    Importa duplas da aba 'Duplas' usando o modelo unificado Team (team_type='dupla').
    Suporta reaproveitamento de duplas existentes pelo nome, criação de dupla nova com ou sem atletas,
    e gera automaticamente chaves eliminatórias ou tabela sazonal (1 ou 2 fases).
    """
    return import_teams_from_workbook(
        request,
        tournament,
        excel_file,
        mode=mode,
        modality="duplas",
        workbook=workbook,
    )
