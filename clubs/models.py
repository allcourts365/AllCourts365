from django.db import models
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver
from multiselectfield import MultiSelectField

class Club(models.Model):
    POSITION_CHOICES = [
        ('top-left', 'Superior Esquerdo'),
        ('top-right', 'Superior Direito'),
        ('bottom-left', 'Inferior Esquerdo'),
        ('bottom-right', 'Inferior Direito'),
        ('center', 'Centro'),
    ]

    name = models.CharField(max_length=200, verbose_name="Nome do Clube")
    is_visible = models.BooleanField(default=True, verbose_name="Visível no site", help_text="Se desmarcado, o clube ficará oculto para os usuários.")
    website = models.URLField(max_length=200, blank=True, null=True, verbose_name="Site do Clube")
    logo = models.ImageField(upload_to='clubs/logos/', null=True, blank=True, verbose_name="Logotipo")
    logo_size = models.IntegerField(default=100, verbose_name="Tamanho do Logo (%)", help_text="Ajuste o tamanho do logo.")
    description = models.TextField(blank=True, verbose_name="Descrição")
    address = models.CharField(max_length=300, blank=True, verbose_name="Endereço")
    rules_pdf = models.FileField(upload_to='clubs/rules/', null=True, blank=True, verbose_name="Regras Gerais do Clube (PDF)", help_text="Upload das regras gerais do clube em formato PDF.")
    administrators = models.ManyToManyField(User, related_name='managed_clubs', blank=True, verbose_name="Administradores")
    has_departments = models.BooleanField(default=False, verbose_name="Possui Departamentos?", help_text="Marque se o clube organiza seus torneios e usuários em departamentos separados (Ex: Tênis, Beach Tennis).")
    allow_visitors = models.BooleanField(default=True, verbose_name="Permitir Visitantes?", help_text="Se marcado, qualquer pessoa pode visitar as páginas do clube sem login. Se desmarcado, apenas membros cadastrados podem visualizar.")
    
    # Configurações Visuais Específicas do Clube (Sobrescrevem o Global se preenchidas)
    favicon = models.ImageField(upload_to='clubs/favicons/', null=True, blank=True, verbose_name="Favicon", help_text="Imagem que aparece na guia do navegador (recomendado: 32x32 ou 64x64)")
    card_image = models.ImageField(upload_to='clubs/cards/', null=True, blank=True, verbose_name="Imagem do Card", help_text="Imagem de capa para o card na lista de clubes (se não preenchida, usa a Imagem de Fundo)")
    card_image_size = models.IntegerField(default=100, verbose_name="Tamanho da Imagem do Card (%)", help_text="Ajuste o zoom da imagem no card.")
    background_image = models.ImageField(upload_to='clubs/backgrounds/', null=True, blank=True, verbose_name="Imagem de Fundo")
    background_video = models.FileField(upload_to='clubs/videos/', null=True, blank=True, verbose_name="Vídeo de Fundo", help_text="Se preenchido, sobrescreve a imagem de fundo. Use .mp4 ou .webm.")
    background_color = models.CharField(max_length=7, null=True, blank=True, verbose_name="Cor de Fundo Fixa (Hex)")
    overlay_color = models.CharField(max_length=7, null=True, blank=True, verbose_name="Cor do Fumê (Overlay)")
    overlay_opacity = models.FloatField(null=True, blank=True, verbose_name="Opacidade do Fumê (0.0 a 1.0)")
    
    highlight_color = models.CharField(max_length=7, null=True, blank=True, verbose_name="Cor de Destaque")
    title_color = models.CharField(max_length=7, null=True, blank=True, verbose_name="Cor do Título Principal")
    subtitle_color = models.CharField(max_length=7, null=True, blank=True, verbose_name="Cor do Subtítulo")
    
    watermark_image = models.ImageField(upload_to='clubs/watermarks/', null=True, blank=True, verbose_name="Marca d'Água do Clube")
    watermark_position = models.CharField(max_length=20, choices=POSITION_CHOICES, null=True, blank=True, verbose_name="Posição da Marca d'Água")
    watermark_opacity = models.FloatField(null=True, blank=True, verbose_name="Opacidade da Marca d'Água")
    watermark_size_percent = models.IntegerField(null=True, blank=True, verbose_name="Tamanho da Marca d'Água (%)")
    
    # Horários de Expediente
    weekday_open = models.TimeField(null=True, blank=True, verbose_name="Abertura (Dias de Semana)")
    weekday_close = models.TimeField(null=True, blank=True, verbose_name="Fechamento (Dias de Semana)")
    saturday_open = models.TimeField(null=True, blank=True, verbose_name="Abertura (Sábados)")
    saturday_close = models.TimeField(null=True, blank=True, verbose_name="Fechamento (Sábados)")
    sunday_open = models.TimeField(null=True, blank=True, verbose_name="Abertura (Domingos/Feriados)")
    sunday_close = models.TimeField(null=True, blank=True, verbose_name="Fechamento (Domingos/Feriados)")
    
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = "Clube / Liga"
        verbose_name_plural = "Clubes / Ligas"

class Department(models.Model):
    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name='departments', verbose_name="Clube")
    name = models.CharField(max_length=200, verbose_name="Nome do Departamento")
    image = models.ImageField(upload_to='departments/cards/', null=True, blank=True, verbose_name="Imagem/Card do Departamento")
    image_size = models.IntegerField(default=100, verbose_name="Tamanho da Imagem (%)", help_text="Ajuste o zoom da imagem no card.")
    rules_pdf = models.FileField(upload_to='departments/rules/', null=True, blank=True, verbose_name="Regulamento (PDF)", help_text="Upload do regulamento do departamento em formato PDF.")
    administrators = models.ManyToManyField(User, related_name='managed_departments', blank=True, verbose_name="Administradores do Departamento")
    is_active = models.BooleanField(default=True, verbose_name="Ativo")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.club.name})"

    class Meta:
        verbose_name = "Departamento"
        verbose_name_plural = "Departamentos"

class Court(models.Model):
    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name='courts', verbose_name="Clube")
    name = models.CharField(max_length=100, verbose_name="Nome da Quadra")
    is_ranking_court = models.BooleanField(default=False, verbose_name="Usada para Jogos de Ranking?")
    is_knockout_court = models.BooleanField(default=False, verbose_name="Usada para Jogos de Torneios Eliminatórios?")

    def __str__(self):
        return f"{self.name} ({self.club.name})"

    class Meta:
        verbose_name = "Quadra"
        verbose_name_plural = "Quadras"

class Player(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='player_profiles', verbose_name="Usuário do Sistema")
    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name='players', verbose_name="Clube")
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True, related_name='players', verbose_name="Departamento", help_text="Válido apenas se o clube utilizar departamentos.")
    name = models.CharField(max_length=200, verbose_name="Nome do Atleta")

    def __str__(self):
        return f"{self.name} ({self.club.name})"
        
    @property
    def short_name(self):
        parts = self.name.strip().split()
        if len(parts) > 1:
            return f"{parts[0]} {parts[-1][0]}."
        return self.name
    
    class Meta:
        unique_together = ('club', 'name')
        verbose_name = "Atleta"
        verbose_name_plural = "Atletas"

class Tournament(models.Model):
    TOURNAMENT_TYPES = [
        ('ranking', 'Ranking Contínuo'),
        ('knockout', 'Torneio Eliminatório'),
    ]
    COMPETITION_TYPES = [
        ('simples', 'Simples'),
        ('duplas', 'Duplas'),
    ]
    SET_FORMATS = [
        ('Formatos tradicionais', [
            ('1_normal', 'Melhor de 1 Set Normal (até 6 games)'),
            ('1_tiebreak', 'Melhor de 1 Set com Tie-break em 6–6'),
            ('3_normal', 'Melhor de 3 Sets Normal'),
            ('3_match_tb', 'Melhor de 3 Sets com Match Tie-break no 3º Set (até 10 pontos)'),
            ('3_super', 'Melhor de 3 Sets com Super Tie-break no 3º Set (até 10 pontos)'),
            ('5_normal', 'Melhor de 5 Sets Normal'),
            ('5_super', 'Melhor de 5 Sets com Super Tie-break no 5º Set'),
        ]),
        ('Formatos alternativos', [
            ('short_4', 'Set Curto (até 4 games) – vence quem chegar a 4 games, com diferença de 2; tie-break em 4–4'),
            ('3_short_4', 'Melhor de 3 Sets Curtos – sets até 4 games'),
            ('set_7', 'Set até 7 Games – vence quem chegar a 7 games, com diferença de 2; tie-break em 6–6'),
            ('set_8', 'Set até 8 Games – vence quem chegar a 8 games, com diferença de 2; tie-break em 8–8'),
            ('set_9', 'Set até 9 Games – vence quem chegar a 9 games, com diferença de 2; tie-break em 8–8'),
            ('pro_set_8', 'Pro Set (até 8 games) – um único set, com tie-break em 8–8'),
            ('fast_4', 'Fast 4 – sets até 4 games, no-ad e tie-break em 3–3'),
            ('3_no_ad', 'Melhor de 3 Sets com No-Ad – sem vantagem após igualdade em 40–40'),
        ]),
        ('Formatos para torneios rápidos', [
            ('match_tb_10', 'Match Tie-break – partida decidida em um único tie-break de 10 pontos'),
            ('3_tb_10', 'Melhor de 3 Tie-breaks – vence quem ganhar dois tie-breaks de 10 pontos'),
            ('1_no_ad', 'Um Set sem Vantagem (No-Ad) – set normal até 6 games, sem vantagem'),
            ('3_short_no_ad', 'Melhor de 3 Sets com Sets Curtos e No-Ad – sets até 4 games, sem vantagem'),
        ]),
    ]
    SINGLE_SET_FORMATS = {
        '1_normal', '1_tiebreak', 'short_4', 'set_7', 'set_8', 'set_9',
        'pro_set_8', 'match_tb_10', '1_no_ad',
    }
    FIVE_SET_FORMATS = {'5_normal', '5_super'}

    @property
    def sets_to_win(self):
        if self.set_format in self.FIVE_SET_FORMATS:
            return 3
        if self.set_format in self.SINGLE_SET_FORMATS:
            return 1
        return 2

    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name='tournaments', verbose_name="Clube")
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True, related_name='tournaments', verbose_name="Departamento", help_text="Obrigatório caso o clube use departamentos.")
    name = models.CharField(max_length=200, verbose_name="Nome do Torneio/Ranking")
    tournament_type = models.CharField(max_length=20, choices=TOURNAMENT_TYPES, default='ranking', verbose_name="Tipo")
    competition_type = MultiSelectField(max_length=50, choices=COMPETITION_TYPES, default='simples', verbose_name="Competição")
    set_format = models.CharField(max_length=20, choices=SET_FORMATS, default='3_normal', verbose_name="Formato de Sets")
    
    current_round = models.IntegerField(verbose_name="Rodada Atual", default=1)
    start_date = models.DateField(verbose_name="Data de Início", null=True, blank=True)
    end_date = models.DateField(verbose_name="Data de Fim", null=True, blank=True)
    number_of_brackets = models.IntegerField(default=1, verbose_name="Número de Chaves (Eliminatório)")
    registration_deadline = models.DateField(verbose_name="Data Limite de Inscrição", null=True, blank=True)
    registration_deadline_time = models.TimeField(
        verbose_name="Hora Limite de Inscrição",
        null=True,
        blank=True,
        help_text="Opcional. Se deixado em branco, as inscrições ficam abertas durante o dia inteiro (até 23:59)."
    )
    use_site_registration = models.BooleanField(default=True, verbose_name="Usar inscrição pelo Site", help_text="Se marcado, ativa o fluxo de inscrição em 3 etapas com pagamento no site. Se desmarcado, a inscrição é controlada externamente pelo ADM.")
    is_active = models.BooleanField(default=True, verbose_name="Ativo (Exibir no site)")
    is_finished = models.BooleanField(default=False, verbose_name="Encerrado")
    hide_brackets = models.BooleanField(
        default=False,
        verbose_name="Ocultar Chaveamento no site",
        help_text="Se marcado, as chaves ficam ocultas no site e exibem 'Chaveamento ainda não publicado'."
    )
    hide_schedule = models.BooleanField(
        default=False,
        verbose_name="Ocultar Programação no site",
        help_text="Se marcado, a programação fica oculta no site e exibe 'Programação ainda não publicada'."
    )
    
    # Informações do Torneio
    from ckeditor.fields import RichTextField
    information = RichTextField(verbose_name="Sobre o Torneio (Regulamento, etc)", blank=True, null=True)
    location_name = models.CharField(max_length=200, verbose_name="Nome do Local", blank=True, null=True)
    location_address = models.CharField(max_length=255, verbose_name="Endereço", blank=True, null=True)
    location_url = models.URLField(verbose_name="Link de Como Chegar (Google Maps, etc)", blank=True, null=True)
    contact_whatsapp = models.CharField(max_length=50, verbose_name="WhatsApp da Organização", blank=True, null=True)
    whatsapp_group_link = models.URLField(verbose_name="Link do Grupo do Torneio", blank=True, null=True)
    message_for_athletes = RichTextField(
        verbose_name="Mensagem de Aviso aos Atletas", 
        help_text="Aviso exibido no topo do torneio. Deixe em branco para não exibir.", 
        blank=True, 
        null=True, 
        default="🎾 NÃO ESQUEÇAM DE COLOCAR NOS GRUPOS AS DATAS E HORÁRIOS DOS JOGOS, ASSIM COMO OS RESULTADOS 🎾"
    )
    fee_observation = models.TextField(verbose_name="Observação sobre as Taxas (Rodapé)", blank=True, null=True, help_text="Ex: O código PIX para pagamento aparece na etapa de pagamento...")
    
    allow_player_scheduling = models.BooleanField(default=True, verbose_name="Atleta pode gerenciar agendamento?")
    allow_player_results = models.BooleanField(default=True, verbose_name="Atleta pode lançar resultados?")
    match_duration = models.IntegerField(default=90, verbose_name="Duração estimada por jogo (minutos)", help_text="Tempo padrão usado no calendário de agendamento. Ex: 90 para 1h30min.")

    use_points_by_set = models.BooleanField(default=True, verbose_name="Habilitar Pontuação por Resultado de Sets")
    points_winner_2x0 = models.IntegerField(null=True, blank=True, default=3, verbose_name="Pontos (Vitória 2x0)")
    points_winner_2x1 = models.IntegerField(null=True, blank=True, default=2, verbose_name="Pontos (Vitória 2x1)")
    points_loser_2x1  = models.IntegerField(null=True, blank=True, default=1, verbose_name="Pontos (Derrota 2x1)")
    points_loser_2x0  = models.IntegerField(null=True, blank=True, default=0, verbose_name="Pontos (Derrota 2x0)")

    # Pontuação por Fase (Torneio Eliminatório — opcional, deixe em branco para não usar)
    use_points_by_round = models.BooleanField(default=False, verbose_name="Habilitar Pontuação por Fase/Avanço")
    pts_round64_participant = models.IntegerField(null=True, blank=True, verbose_name="Round 64 — Pts por Participação")
    pts_round64_winner      = models.IntegerField(null=True, blank=True, verbose_name="Round 64 — Pts por Vitória")
    pts_round32_participant = models.IntegerField(null=True, blank=True, verbose_name="Round 32 — Pts por Participação")
    pts_round32_winner      = models.IntegerField(null=True, blank=True, verbose_name="Round 32 — Pts por Vitória")
    pts_round16_participant = models.IntegerField(null=True, blank=True, verbose_name="Round 16 — Pts por Participação")
    pts_round16_winner      = models.IntegerField(null=True, blank=True, verbose_name="Round 16 — Pts por Vitória")
    pts_oitavas_participant = models.IntegerField(null=True, blank=True, verbose_name="Oitavas — Pts por Participação")
    pts_oitavas_winner      = models.IntegerField(null=True, blank=True, verbose_name="Oitavas — Pts por Vitória")
    pts_quartas_participant = models.IntegerField(null=True, blank=True, verbose_name="Quartas — Pts por Participação")
    pts_quartas_winner      = models.IntegerField(null=True, blank=True, verbose_name="Quartas — Pts por Vitória")
    pts_semi_participant    = models.IntegerField(null=True, blank=True, verbose_name="Semifinal — Pts por Participação")
    pts_semi_winner         = models.IntegerField(null=True, blank=True, verbose_name="Semifinal — Pts por Vitória")
    pts_final_participant   = models.IntegerField(null=True, blank=True, verbose_name="Final — Pts por Participação (Vice)")
    pts_final_winner        = models.IntegerField(null=True, blank=True, verbose_name="Final — Pts por Vitória (Campeão)")
    pts_campeon             = models.IntegerField(null=True, blank=True, verbose_name="Campeão — Pts Extras")

    @property
    def has_matches(self):
        return Match.objects.filter(
            models.Q(category__tournament=self) | models.Q(tournament=self)
        ).exists()

    @property
    def registration_deadline_dt(self):
        if not self.registration_deadline:
            return None
        import datetime
        from django.utils import timezone
        end_time = self.registration_deadline_time or datetime.time(23, 59, 59)
        naive_dt = datetime.datetime.combine(self.registration_deadline, end_time)
        return timezone.make_aware(naive_dt, timezone.get_current_timezone())

    @property
    def registration_deadline_display(self):
        if not self.registration_deadline:
            return ""
        date_str = self.registration_deadline.strftime("%d/%m/%Y")
        if self.registration_deadline_time:
            return f"{date_str} às {self.registration_deadline_time.strftime('%H:%M')}"
        return date_str

    @property
    def lifecycle_status(self):
        if self.is_finished:
            return 'finished'
        from django.utils import timezone
        now = timezone.localtime()
        today = now.date()
        deadline_dt = self.registration_deadline_dt
        if deadline_dt:
            if now <= deadline_dt:
                return 'registration_open'
            if (self.start_date and today < self.start_date) or not self.has_matches:
                return 'registration_closed'
            return 'in_progress'
        if not self.has_matches and self.use_site_registration:
            return 'registration_open'
        if self.start_date and today < self.start_date:
            return 'registration_closed'
        return 'in_progress'

    @property
    def is_in_registration_phase(self):
        return self.lifecycle_status == 'registration_open'

    @property
    def is_registration_closed(self):
        return self.lifecycle_status == 'registration_closed'

    def __str__(self):
        return f"{self.name} - {self.club.name}"

    def save(self, *args, **kwargs):
        if self.tournament_type == 'knockout':
            self.allow_player_scheduling = False
            self.allow_player_results = False
        super().save(*args, **kwargs)
        if self.pk:
            for cat in self.categories.all():
                cat.recalculate_points()
                
    class Meta:
        verbose_name = "Torneio/Ranking Base"
        verbose_name_plural = "Torneios/Rankings Base"

class TournamentFee(models.Model):
    tournament = models.ForeignKey(Tournament, on_delete=models.CASCADE, related_name='fees')
    name = models.CharField(max_length=100, verbose_name="Nome (Ex: Associado, Convidado)")
    payment_method = models.CharField(max_length=100, default="Pagamento via PIX", verbose_name="Forma de Pagamento")
    price = models.DecimalField(max_digits=8, decimal_places=2, verbose_name="Valor (R$)")
    pix_code = models.TextField(blank=True, null=True, verbose_name="Código PIX Específico", help_text="Código PIX Copia e Cola para este perfil/valor.")

    class Meta:
        verbose_name = "Taxa de Inscrição"
        verbose_name_plural = "Taxas de Inscrição"
        
    def __str__(self):
        return f"{self.name} - R$ {self.price}"

class RankingTournament(Tournament):
    class Meta:
        proxy = True
        verbose_name = "Torneio Sazonal"
        verbose_name_plural = "Torneios Sazonais"

class KnockoutTournament(Tournament):
    class Meta:
        proxy = True
        verbose_name = "Torneio Eliminatório"
        verbose_name_plural = "Torneios Eliminatórios"

class Category(models.Model):
    tournament = models.ForeignKey(Tournament, on_delete=models.CASCADE, related_name='categories')
    name = models.CharField(max_length=100, verbose_name="Nome da Categoria")
    use_limited_registrations = models.BooleanField(default=False, verbose_name="Usar inscrições limitadas?")
    max_players = models.IntegerField(null=True, blank=True, verbose_name="Limite de Inscritos", help_text="Válido se a opção acima estiver marcada")
    is_finished = models.BooleanField(default=False, verbose_name="Encerrada")

    def __str__(self):
        return f"{self.tournament.name} - {self.name}"

    def recalculate_points(self):
        # Zera tudo
        for cp in self.players.all():
            cp.points = 0
            cp.matches_played = 0
            cp.wins = 0
            cp.losses = 0
            cp.save()
            
        tournament = self.tournament
        use_set = getattr(tournament, 'use_points_by_set', True)
        use_round = getattr(tournament, 'use_points_by_round', False)
        
        from django.db.models import Max
        max_rounds_dict = self.matches.aggregate(Max('round_number'))
        max_rounds = max_rounds_dict.get('round_number__max') or 1
        
        player_points = {}
        player_stats = {}
        for cp in self.players.all():
            player_points[cp.player_id] = 0
            player_stats[cp.player_id] = {'wins': 0, 'losses': 0, 'matches_played': 0, 'round_points': 0}
            
        # Calcula pontos por sets e computa wins/losses/matches
        for match in self.matches.filter(status='completed'):
            pa_id = match.player_a_id
            pb_id = match.player_b_id
            
            if pa_id and pa_id in player_stats:
                player_stats[pa_id]['matches_played'] += 1
            if pb_id and pb_id in player_stats:
                player_stats[pb_id]['matches_played'] += 1
                
            if match.winner:
                wid = match.winner_id
                lid = pb_id if wid == pa_id else pa_id
                
                if wid in player_stats:
                    player_stats[wid]['wins'] += 1
                if lid in player_stats:
                    player_stats[lid]['losses'] += 1
                    
                if use_set:
                    sa = match.sets_a or 0
                    sb = match.sets_b or 0
                    if wid == pa_id:
                        if sb == 0:
                            player_points[wid] += (tournament.points_winner_2x0 or 0)
                            if lid in player_points: player_points[lid] += (tournament.points_loser_2x0 or 0)
                        else:
                            player_points[wid] += (tournament.points_winner_2x1 or 0)
                            if lid in player_points: player_points[lid] += (tournament.points_loser_2x1 or 0)
                    else:
                        if sa == 0:
                            player_points[wid] += (tournament.points_winner_2x0 or 0)
                            if lid in player_points: player_points[lid] += (tournament.points_loser_2x0 or 0)
                        else:
                            player_points[wid] += (tournament.points_winner_2x1 or 0)
                            if lid in player_points: player_points[lid] += (tournament.points_loser_2x1 or 0)

        # Calcula pontos por round (fase)
        if use_round:
            for match in self.matches.exclude(status='cancelled'):
                pa_id = match.player_a_id
                pb_id = match.player_b_id
                rounds_left = max_rounds - match.round_number
                is_completed = (match.status == 'completed')
                
                def get_round_pts(is_winner):
                    if rounds_left == 0:
                        if is_completed and is_winner:
                            return tournament.pts_campeon or tournament.pts_final_winner or 0
                        return tournament.pts_final_participant or 0
                    elif rounds_left == 1:
                        return (tournament.pts_semi_winner or 0) if is_completed and is_winner else (tournament.pts_semi_participant or 0)
                    elif rounds_left == 2:
                        return (tournament.pts_quartas_winner or 0) if is_completed and is_winner else (tournament.pts_quartas_participant or 0)
                    elif rounds_left == 3:
                        win_pts = tournament.pts_oitavas_winner or tournament.pts_round16_winner or 0
                        part_pts = tournament.pts_oitavas_participant or tournament.pts_round16_participant or 0
                        return win_pts if is_completed and is_winner else part_pts
                    elif rounds_left == 4:
                        return (tournament.pts_round32_winner or 0) if is_completed and is_winner else (tournament.pts_round32_participant or 0)
                    elif rounds_left == 5:
                        return (tournament.pts_round64_winner or 0) if is_completed and is_winner else (tournament.pts_round64_participant or 0)
                    return 0

                if pa_id and pa_id in player_stats:
                    pts = get_round_pts(is_winner=(match.winner_id == pa_id))
                    if pts > player_stats[pa_id]['round_points']:
                        player_stats[pa_id]['round_points'] = pts
                        
                if pb_id and pb_id in player_stats:
                    pts = get_round_pts(is_winner=(match.winner_id == pb_id))
                    if pts > player_stats[pb_id]['round_points']:
                        player_stats[pb_id]['round_points'] = pts

            for pid, stats in player_stats.items():
                player_points[pid] += stats['round_points']
                
        # Atualiza os jogadores
        for cp in self.players.all():
            pid = cp.player_id
            cp.points = player_points.get(pid, 0)
            cp.matches_played = player_stats[pid]['matches_played']
            cp.wins = player_stats[pid]['wins']
            cp.losses = player_stats[pid]['losses']
            cp.save()

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        # Sincroniza o status do Torneio se todas as categorias estiverem encerradas
        tournament = self.tournament
        if tournament.categories.exists() and not tournament.categories.filter(is_finished=False).exists():
            if not tournament.is_finished:
                tournament.is_finished = True
                tournament.save(update_fields=['is_finished'])
        elif tournament.categories.filter(is_finished=False).exists():
            if tournament.is_finished:
                tournament.is_finished = False
                tournament.save(update_fields=['is_finished'])

    class Meta:
        unique_together = ('tournament', 'name')
        verbose_name = "Categoria"
        verbose_name_plural = "Categorias"

class CategoryPlayer(models.Model):
    PAYMENT_STATUS_CHOICES = [
        ('pending', 'Pendente de Pagamento'),
        ('approved', 'Confirmada'),
        ('waitlist', 'Fila de Espera'),
        ('pending_waitlist', 'Pendente Fila de Espera'),
        ('cancelled', 'Cancelada'),
    ]

    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name='players')
    player = models.ForeignKey(Player, on_delete=models.CASCADE)
    fee = models.ForeignKey('TournamentFee', on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Taxa Escolhida")
    payment_status = models.CharField(max_length=20, choices=PAYMENT_STATUS_CHOICES, default='approved', verbose_name="Status do Pagamento")
    points = models.IntegerField(default=0, verbose_name="Pontos")
    matches_played = models.IntegerField(default=0, verbose_name="Jogos")
    wins = models.IntegerField(default=0, verbose_name="Vitórias")
    losses = models.IntegerField(default=0, verbose_name="Derrotas")
    is_seed = models.BooleanField(default=False, verbose_name="Cabeça de Chave")
    seed_number = models.IntegerField(null=True, blank=True, verbose_name="Nº Cabeça de Chave")

    # Auditoria de Consentimento (LGPD e Uso de Imagem)
    terms_accepted = models.BooleanField(default=False, verbose_name="Termos Aceitos na Inscrição")
    terms_version = models.CharField(max_length=50, blank=True, verbose_name="Versão dos Termos")
    consent_ip = models.GenericIPAddressField(null=True, blank=True, verbose_name="IP do Aceite")
    consent_date = models.DateTimeField(null=True, blank=True, verbose_name="Data/Hora do Aceite")

    def __str__(self):
        return f"{self.player.name} - {self.category.name}"

    class Meta:
        unique_together = ('category', 'player')
        verbose_name = "Inscrição na Competição"
        verbose_name_plural = "Inscrições nas Competições"
        ordering = ['-points', '-wins', 'matches_played']

class Match(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pendente'),
        ('completed', 'Finalizado'),
        ('cancelled', 'Não Ocorreu (Cancelado)'),
    ]

    RESULT_STATUS_CHOICES = [
        ('unreported', 'Não Lançado'),
        ('pending_approval', 'Aguardando Aprovação'),
        ('approved', 'Aprovado'),
        ('rejected', 'Rejeitado'),
    ]

    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name='matches', null=True, blank=True)
    tournament = models.ForeignKey(Tournament, on_delete=models.CASCADE, related_name='all_matches', null=True, blank=True)
    round_number = models.IntegerField(verbose_name="Rodada")
    player_a = models.ForeignKey(Player, on_delete=models.CASCADE, related_name='matches_as_a', null=True, blank=True)
    player_b = models.ForeignKey(Player, on_delete=models.CASCADE, related_name='matches_as_b', null=True, blank=True)
    
    SCHEDULE_STATUS_CHOICES = [
        ('unagendado', 'Não Agendado'),
        ('aguardando_adversario', 'Aguardando Adversário'),
        ('agendado', 'Agendado'),
    ]
    schedule_status = models.CharField(max_length=30, choices=SCHEDULE_STATUS_CHOICES, default='unagendado')
    proposed_datetime = models.DateTimeField(null=True, blank=True)
    proposed_court = models.ForeignKey('clubs.Court', on_delete=models.SET_NULL, null=True, blank=True, related_name='proposed_matches')
    proposed_by = models.ForeignKey(Player, on_delete=models.SET_NULL, null=True, blank=True, related_name='proposed_schedules')
    # Workflow de lançamento de resultados
    result_status = models.CharField(max_length=20, choices=RESULT_STATUS_CHOICES, default='unreported')
    reported_by = models.ForeignKey(Player, on_delete=models.SET_NULL, null=True, blank=True, related_name='reported_results')
    proposed_result_json = models.JSONField(null=True, blank=True, verbose_name="Resultado Proposto")
    
    sets_a = models.IntegerField(null=True, blank=True, verbose_name="Sets Ganhos (A)")
    wo_a = models.BooleanField(default=False, verbose_name="WO")
    sets_b = models.IntegerField(null=True, blank=True, verbose_name="Sets Ganhos (B)")
    wo_b = models.BooleanField(default=False, verbose_name="WO")
    
    set1_a = models.IntegerField(null=True, blank=True, verbose_name="Set 1 (A)")
    set1_b = models.IntegerField(null=True, blank=True, verbose_name="Set 1 (B)")
    set2_a = models.IntegerField(null=True, blank=True, verbose_name="Set 2 (A)")
    set2_b = models.IntegerField(null=True, blank=True, verbose_name="Set 2 (B)")
    set3_a = models.IntegerField(null=True, blank=True, verbose_name="Set 3 (A)")
    set3_b = models.IntegerField(null=True, blank=True, verbose_name="Set 3 (B)")
    set4_a = models.IntegerField(null=True, blank=True, verbose_name="Set 4 (A)")
    set4_b = models.IntegerField(null=True, blank=True, verbose_name="Set 4 (B)")
    set5_a = models.IntegerField(null=True, blank=True, verbose_name="Set 5 (A)")
    set5_b = models.IntegerField(null=True, blank=True, verbose_name="Set 5 (B)")
    
    court = models.ForeignKey('clubs.Court', on_delete=models.SET_NULL, null=True, blank=True, related_name='matches', verbose_name="Quadra Reservada")
    scheduled_datetime = models.DateTimeField(null=True, blank=True, verbose_name="Data e Hora Agendada")
    
    next_match = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='previous_matches')
    phase = models.CharField(max_length=50, blank=True, verbose_name="Fase")
    position_in_bracket = models.IntegerField(null=True, blank=True)
    is_bye = models.BooleanField(default=False, verbose_name="Jogo BYE (Avanço Automático)")
    winner = models.ForeignKey(Player, on_delete=models.SET_NULL, null=True, blank=True, related_name='won_matches')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')

    @property
    def end_datetime(self):
        from datetime import timedelta
        if self.scheduled_datetime:
            duration = 90
            if self.tournament and self.tournament.match_duration:
                duration = self.tournament.match_duration
            return self.scheduled_datetime + timedelta(minutes=duration)
        return None

    @property
    def is_past(self):
        from django.utils import timezone
        if self.scheduled_datetime:
            return self.scheduled_datetime < timezone.now()
        return False

    def __str__(self):
        pa = self.player_a.name if self.player_a else "TBD"
        pb = self.player_b.name if self.player_b else "TBD"
        return f"{pa} vs {pb}"

    def save(self, *args, **kwargs):
        # WhatsApp Notification Logic
        is_new = self.pk is None
        old_schedule = None
        old_court = None
        
        if not is_new:
            try:
                old_match = Match.objects.get(pk=self.pk)
                old_schedule = old_match.scheduled_datetime
                old_court = old_match.court
            except Match.DoesNotExist:
                pass

        # Auto-calcula sets_a e sets_b com base nos games, se preenchidos
        has_games = any(v is not None for v in [
            self.set1_a, self.set1_b, self.set2_a, self.set2_b,
            self.set3_a, self.set3_b, self.set4_a, self.set4_b,
            self.set5_a, self.set5_b
        ])
        
        sa = self.sets_a or 0
        sb = self.sets_b or 0
        
        sets_to_win = self.tournament.sets_to_win if self.tournament else 2
            
        if self.wo_a:
            sa = 0
            sb = sets_to_win
            self.sets_a = 0
            self.sets_b = sets_to_win
        elif self.wo_b:
            sa = sets_to_win
            sb = 0
            self.sets_a = sets_to_win
            self.sets_b = 0
        elif has_games:
            sa = 0
            sb = 0
            sets = [
                (self.set1_a, self.set1_b),
                (self.set2_a, self.set2_b),
                (self.set3_a, self.set3_b),
                (self.set4_a, self.set4_b),
                (self.set5_a, self.set5_b),
            ]
            for ga, gb in sets:
                if ga is not None and gb is not None:
                    if ga > gb: sa += 1
                    elif gb > ga: sb += 1
            
            self.sets_a = sa
            self.sets_b = sb
            
        # Lógica Automática de Status e Vencedor baseada no Formato do Torneio
        if self.tournament and not self.is_bye:
            sets_to_win = self.tournament.sets_to_win
            
            if sa >= sets_to_win or sb >= sets_to_win:
                self.status = 'completed'
                self.winner = self.player_a if sa > sb else self.player_b
            elif self.status != 'cancelled':
                self.status = 'pending'
                self.winner = None
                
        if self.status == 'completed' and self.schedule_status == 'aguardando_adversario':
            self.schedule_status = 'agendado'
            
        # Consistência de Agendamento ADM
        # Se o admin preencheu a data, mas o status não é agendado, força para agendado
        if self.scheduled_datetime and self.schedule_status != 'agendado':
            # Mas se ele explicitamente mudou pra 'unagendado' e ESQUECEU de apagar a data, apaga a data
            if not is_new and old_schedule == self.scheduled_datetime and self.schedule_status == 'unagendado':
                self.scheduled_datetime = None
                self.court = None
            else:
                self.schedule_status = 'agendado'
                
        # Se o admin apagou a data, muda o status para unagendado
        if not self.scheduled_datetime and self.schedule_status == 'agendado':
            self.schedule_status = 'unagendado'
                    
        super().save(*args, **kwargs)
        
        # Dispara notificações via WhatsApp pós-save
        from .whatsapp import notify_match_scheduled, notify_match_updated
        
        if self.scheduled_datetime and self.court:
            # Caso 1: Foi agendado agora (antes não tinha horário)
            if not is_new and old_schedule is None:
                try:
                    notify_match_scheduled(self)
                except Exception as e:
                    import logging
                    logging.getLogger(__name__).error(f"Erro ao notificar agendamento via WhatsApp: {e}")
            
            # Caso 2: Já estava agendado, mas mudou horário ou quadra
            elif not is_new and old_schedule is not None:
                if old_schedule != self.scheduled_datetime or old_court != self.court:
                    try:
                        notify_match_updated(self)
                    except Exception as e:
                        import logging
                        logging.getLogger(__name__).error(f"Erro ao notificar atualização via WhatsApp: {e}")

from django.db.models.signals import post_delete

@receiver(post_save, sender=Match)
@receiver(post_delete, sender=Match)
def update_category_points(sender, instance, **kwargs):
    try:
        if getattr(instance, 'category_id', None):
            instance.category.recalculate_points()
    except Exception:
        pass

@receiver(post_save, sender=Match)
def auto_advance_bracket_winner(sender, instance, created, **kwargs):
    """Quando um jogo do bracket é finalizado, avança o vencedor para a próxima fase automaticamente."""
    if instance.status == 'completed' and instance.winner and instance.next_match and instance.position_in_bracket is not None:
        next_m = instance.next_match
        pos = instance.position_in_bracket
        if pos % 2 != 0:  # Ímpar vai para player_a
            if next_m.player_a_id != instance.winner_id:
                Match.objects.filter(pk=next_m.pk).update(player_a=instance.winner)
        else:             # Par vai para player_b
            if next_m.player_b_id != instance.winner_id:
                Match.objects.filter(pk=next_m.pk).update(player_b=instance.winner)
