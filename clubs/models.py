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
    has_departments = models.BooleanField(default=False, verbose_name="Possui Esportes?", help_text="Marque se o clube organiza seus torneios e usuários em esportes separados (Ex: Tênis, Futebol, Beach Tennis).")
    allow_visitors = models.BooleanField(default=True, verbose_name="Permitir Visitantes?", help_text="Se marcado, qualquer pessoa pode visitar as páginas do clube sem login. Se desmarcado, apenas membros cadastrados podem visualizar.")
    
    # Configurações Visuais Específicas do Clube (Sobrescrevem o Global se preenchidas)
    favicon = models.ImageField(upload_to='clubs/favicons/', null=True, blank=True, verbose_name="Favicon", help_text="Imagem que aparece na guia do navegador (recomendado: 32x32 ou 64x64)")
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
    
    # Configurações de Amistosos entre Equipes
    allow_friendly_matches = models.BooleanField(
        default=True,
        verbose_name="Habilitar seção de Amistosos entre Equipes?",
        help_text="Permite que capitães de equipes convidem outras equipes do clube para partidas amistosas."
    )
    allow_friendly_scheduling = models.BooleanField(
        default=True,
        verbose_name="Capitão pode agendar quadra/horário em Amistosos?",
        help_text="Se marcado, capitães podem propor e confirmar data/horário/quadra nos amistosos."
    )
    allow_friendly_results = models.BooleanField(
        default=True,
        verbose_name="Capitão pode lançar resultados em Amistosos?",
        help_text="Se marcado, capitães podem lançar e aprovar placares nos amistosos."
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = "Clube / Liga"
        verbose_name_plural = "Clubes / Ligas"

class Department(models.Model):
    SPORT_TYPE_CHOICES = [
        ('individual', 'Individual / Raquete (Tênis, Beach Tennis, Padel, etc.)'),
        ('collective', 'Coletivo / Equipes (Futebol, Futsal, Basquete, Vôlei, Handebol, etc.)'),
        ('both', 'Misto (Individual e Coletivo)'),
    ]

    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name='departments', verbose_name="Clube")
    name = models.CharField(max_length=200, verbose_name="Nome do Esporte")
    sport_type = models.CharField(max_length=20, choices=SPORT_TYPE_CHOICES, default='individual', verbose_name="Perfil da Modalidade")
    rules_pdf = models.FileField(upload_to='departments/rules/', null=True, blank=True, verbose_name="Regulamento (PDF)", help_text="Upload do regulamento do esporte em formato PDF.")
    administrators = models.ManyToManyField(User, related_name='managed_departments', blank=True, verbose_name="Administradores do Esporte")
    is_active = models.BooleanField(default=True, verbose_name="Ativo")
    created_at = models.DateTimeField(auto_now_add=True)

    COLLECTIVE_SPORT_KEYWORDS = (
        'futebol', 'futsal', 'society', 'basquete', 'basketball', 'handebol', 'handball',
        'vôlei', 'volei', 'voley', 'volleyball', 'rugby', 'hóquei', 'hoquei', 'polo aquático', 'polo aquatico',
    )
    INDIVIDUAL_OVERRIDE_KEYWORDS = (
        'futevôlei', 'futevolei', 'praia', 'beach', 'tênis', 'tenis', 'padel', 'squash', 'ping', 'mesa', 'badminton',
    )

    @property
    def effective_sport_type(self):
        if self.sport_type in ('collective', 'both'):
            return self.sport_type
        name_low = (self.name or '').strip().lower()
        if not any(k in name_low for k in self.INDIVIDUAL_OVERRIDE_KEYWORDS):
            if any(k in name_low for k in self.COLLECTIVE_SPORT_KEYWORDS):
                return 'collective'
        if self.pk:
            has_equipes = self.teams.filter(is_active=True, team_type='equipe').exists()
            has_duplas = self.teams.filter(is_active=True, team_type='dupla').exists()
            has_simples_tourn = self.tournaments.filter(competition_type__icontains='simples').exists()
            if has_equipes and not has_duplas and not has_simples_tourn:
                return 'collective'
        return self.sport_type or 'individual'

    DIRECT_SCORE_ONLY_KEYWORDS = (
        'futebol', 'futsal', 'society', 'basquete', 'basketball', 'handebol', 'handball',
        'rugby', 'hóquei', 'hoquei', 'polo aquático', 'polo aquatico',
    )
    SETS_POINTS_KEYWORDS = (
        'vôlei', 'volei', 'voley', 'volleyball', 'futevôlei', 'futevolei',
        'ping', 'tênis de mesa', 'tenis de mesa', 'badminton', 'squash', 'pickleball',
    )
    SETS_GAMES_KEYWORDS = (
        'tênis', 'tenis', 'padel', 'beach tennis',
    )

    @property
    def allowed_scoring_systems(self):
        name_low = (self.name or '').strip().lower()
        # Futevôlei e Tênis de Mesa caem em Sets por Pontos (antes de checar futebol/tênis)
        if any(k in name_low for k in self.SETS_POINTS_KEYWORDS):
            return [
                ('sets_points', 'Sets por Pontos'),
                ('direct_score', 'Placar Direto (Pontos)'),
            ]
        if any(k in name_low for k in self.DIRECT_SCORE_ONLY_KEYWORDS):
            return [
                ('direct_score', 'Placar Direto (Gols / Pontos)'),
            ]
        if any(k in name_low for k in self.SETS_GAMES_KEYWORDS):
            return [
                ('sets_games', 'Sets com Games'),
                ('sets_points', 'Sets por Pontos'),
                ('direct_score', 'Placar Direto (Pontos)'),
            ]
        if self.effective_sport_type == 'collective':
            return [
                ('direct_score', 'Placar Direto (Gols / Pontos)'),
                ('sets_points', 'Sets por Pontos'),
            ]
        return [
            ('sets_games', 'Sets com Games'),
            ('sets_points', 'Sets por Pontos'),
            ('direct_score', 'Placar Direto (Pontos)'),
        ]

    @property
    def is_tennis_icon(self):
        name_low = (self.name or '').strip().lower()
        if any(k in name_low for k in ('mesa', 'ping')):
            return False
        return any(k in name_low for k in ('tênis', 'tenis', 'beach tennis', 'padel', 'squash'))

    @property
    def icon_class(self):
        name_low = (self.name or '').strip().lower()
        if any(k in name_low for k in ('mesa', 'ping', 'pickleball')):
            return 'fas fa-table-tennis-paddle-ball'
        if any(k in name_low for k in ('futevôlei', 'futevolei', 'vôlei', 'volei', 'voley', 'volleyball')):
            return 'fas fa-volleyball'
        if any(k in name_low for k in ('futebol americano', 'rugby')):
            return 'fas fa-football'
        if any(k in name_low for k in ('futebol', 'futsal', 'society', 'soccer')):
            return 'fas fa-futbol'
        if any(k in name_low for k in ('basquete', 'basketball')):
            return 'fas fa-basketball'
        if any(k in name_low for k in ('natação', 'natacao', 'polo aquático', 'polo aquatico')):
            return 'fas fa-person-swimming'
        if any(k in name_low for k in ('corrida', 'atletismo', 'running')):
            return 'fas fa-person-running'
        if any(k in name_low for k in ('ciclismo', 'bike', 'pedal')):
            return 'fas fa-bicycle'
        if any(k in name_low for k in ('golfe', 'golf')):
            return 'fas fa-golf-ball-tee'
        if any(k in name_low for k in ('beisebol', 'baseball', 'softball')):
            return 'fas fa-baseball'
        if any(k in name_low for k in ('hóquei', 'hoquei', 'hockey')):
            return 'fas fa-hockey-puck'
        if any(k in name_low for k in ('boliche', 'bowling')):
            return 'fas fa-bowling-ball'
        if any(k in name_low for k in ('musculação', 'musculacao', 'crossfit', 'academia', 'fitness')):
            return 'fas fa-dumbbell'
        if any(k in name_low for k in ('handebol', 'handball')):
            return 'fas fa-baseball'
        if any(k in name_low for k in ('tênis', 'tenis', 'padel', 'squash', 'badminton')):
            return 'fas fa-table-tennis-paddle-ball'
        return 'fas fa-trophy'

    @property
    def supports_friendlies(self):
        return bool(self.club_id and self.club.allow_friendly_matches)

    def __str__(self):
        return f"{self.name} ({self.club.name})"

    class Meta:
        verbose_name = "Esporte"
        verbose_name_plural = "Esportes"

class Court(models.Model):
    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name='courts', verbose_name="Clube")
    department = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='courts',
        verbose_name="Esporte",
        help_text="Opcional. Se preenchido, este local será usado apenas nos torneios e amistosos deste esporte (ex: Tênis vs Futebol). Deixe em branco para uso geral do clube.",
    )
    name = models.CharField(max_length=100, verbose_name="Nome da Quadra / Campo")
    is_ranking_court = models.BooleanField(default=False, verbose_name="Usada para Jogos de Ranking?")
    is_knockout_court = models.BooleanField(default=False, verbose_name="Usada para Jogos de Torneios Eliminatórios?")
    is_friendly_court = models.BooleanField(default=True, verbose_name="Usada para Jogos Amistosos?")

    @classmethod
    def for_context(cls, club, department=None, **flag_filters):
        """
        Retorna os locais de jogo (quadras/campos) elegíveis para um clube e departamento:
        - Se o departamento possuir ao menos um local vinculado, usa SOMENTE os locais desse departamento.
        - Se o departamento não possuir locais vinculados ainda, usa locais sem departamento (uso geral do clube),
          nunca misturando locais de outros departamentos.
        - Se `department` for None, prioriza locais sem departamento; se não houver, retorna todos do clube.
        """
        if club is None:
            return cls.objects.none()
        club_id = club.id if hasattr(club, 'id') else club
        base_qs = cls.objects.filter(club_id=club_id)
        if department is not None:
            dept_id = department.id if hasattr(department, 'id') else department
            if base_qs.filter(department_id=dept_id).exists():
                return base_qs.filter(department_id=dept_id, **flag_filters)
            return base_qs.filter(department__isnull=True, **flag_filters)
        if base_qs.filter(department__isnull=True).exists():
            return base_qs.filter(department__isnull=True, **flag_filters)
        return base_qs.filter(**flag_filters)

    def __str__(self):
        if self.department_id:
            return f"{self.name} ({self.club.name} — {self.department.name})"
        return f"{self.name} ({self.club.name})"

    class Meta:
        verbose_name = "Quadra / Campo"
        verbose_name_plural = "Quadras / Campos"

class Player(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='player_profiles', verbose_name="Usuário do Sistema")
    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name='players', verbose_name="Clube")
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True, related_name='players', verbose_name="Esporte Principal (Legado)", help_text="Mantido por compatibilidade. Use 'Esportes que pratica' para vincular um ou mais esportes.")
    departments = models.ManyToManyField(Department, blank=True, related_name='athletes', verbose_name="Esportes que pratica", help_text="Esportes em que o atleta participa neste clube (preenchido automaticamente ao jogar torneios/equipes ou editável no perfil).")
    name = models.CharField(max_length=200, verbose_name="Nome do Atleta")

    @classmethod
    def for_department(cls, club, department=None):
        """Retorna atletas do clube vinculados ao esporte informado (M2M departments ou FK legado department)."""
        from django.db.models import Q
        qs = cls.objects.filter(club=club)
        if department is not None:
            dept_id = department.pk if hasattr(department, 'pk') else department
            qs = qs.filter(Q(departments__id=dept_id) | Q(department_id=dept_id)).distinct()
        return qs.order_by('name')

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


class Team(models.Model):
    TEAM_TYPE_CHOICES = [
        ('equipe', 'Equipe'),
        ('dupla', 'Dupla'),
    ]
    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name='teams', verbose_name="Clube")
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True, related_name='teams', verbose_name="Esporte")
    team_type = models.CharField(max_length=20, choices=TEAM_TYPE_CHOICES, default='equipe', verbose_name="Tipo")
    name = models.CharField(max_length=150, verbose_name="Nome da Equipe / Dupla")
    logo = models.ImageField(upload_to='teams/logos/', null=True, blank=True, verbose_name="Escudo / Brasão")
    captain = models.ForeignKey('Player', on_delete=models.SET_NULL, null=True, blank=True, related_name='captained_teams', verbose_name="Capitão / Responsável")
    members = models.ManyToManyField('Player', through='TeamMember', related_name='teams', verbose_name="Elenco de Atletas")
    invite_code = models.CharField(max_length=32, unique=True, blank=True, verbose_name="Código de Convite")
    is_active = models.BooleanField(default=True, verbose_name="Equipe Ativa")
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self.invite_code:
            import uuid
            self.invite_code = uuid.uuid4().hex[:12].upper()
        super().save(*args, **kwargs)
        if self.captain_id:
            TeamMember.objects.update_or_create(
                team=self,
                player_id=self.captain_id,
                defaults={'role': 'captain'}
            )

    def __str__(self):
        return f"{self.name} ({self.club.name})"

    class Meta:
        unique_together = ('club', 'name')
        verbose_name = "Equipe"
        verbose_name_plural = "Equipes"
        ordering = ['name']


class TeamMember(models.Model):
    ROLE_CHOICES = [
        ('captain', 'Capitão'),
        ('player', 'Jogador Titular/Reserva'),
        ('staff', 'Comissão / Técnico'),
    ]
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name='team_memberships', verbose_name="Equipe")
    player = models.ForeignKey('Player', on_delete=models.CASCADE, related_name='team_memberships', verbose_name="Atleta")
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='player', verbose_name="Função")
    jersey_number = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name="Número da Camisa")
    joined_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.player.name} ({self.team.name} - {self.get_role_display()})"

    class Meta:
        unique_together = ('team', 'player')
        verbose_name = "Membro da Equipe"
        verbose_name_plural = "Membros das Equipes"
        ordering = ['role', 'player__name']

class Tournament(models.Model):
    TOURNAMENT_TYPES = [
        ('ranking', 'Ranking Contínuo'),
        ('knockout', 'Torneio Eliminatório'),
    ]
    SEASON_FORMATS = [
        ('pontos_corridos', 'Pontos Corridos (Padrão)'),
        ('duas_fases', 'Duas Fases (1ª Fase Classificatória + 2ª Fase Mata-Mata)'),
    ]
    KNOCKOUT_SIZE_CHOICES = [
        (4, '4 Classificados (Semifinais → Final)'),
        (8, '8 Classificados (Quartas de Final → Semifinais → Final)'),
        (16, '16 Classificados (Oitavas → Quartas → Semifinais → Final)'),
    ]
    KNOCKOUT_LEGS_CHOICES = [
        (1, 'Jogo Único (Padrão)'),
        (2, 'Ida e Volta (Placar Agregado)'),
    ]
    COMPETITION_TYPES = [
        ('simples', 'Simples'),
        ('duplas', 'Duplas'),
        ('equipes', 'Equipes / Coletivo'),
    ]
    SCORING_SYSTEMS = [
        ('sets_games', 'Sets com Games (Tênis, Beach Tennis, Padel)'),
        ('sets_points', 'Sets por Pontos (Vôlei, Futevôlei)'),
        ('direct_score', 'Placar Direto / Gols / Pontos (Futebol, Futsal, Basquete, Handebol)'),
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
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True, related_name='tournaments', verbose_name="Esporte", help_text="Obrigatório caso o clube use esportes.")
    name = models.CharField(max_length=200, verbose_name="Nome do Torneio/Ranking")
    tournament_type = models.CharField(max_length=20, choices=TOURNAMENT_TYPES, default='ranking', verbose_name="Tipo")
    competition_type = MultiSelectField(max_length=50, choices=COMPETITION_TYPES, default='simples', verbose_name="Competição")
    scoring_system = models.CharField(
        max_length=20,
        choices=SCORING_SYSTEMS,
        default='sets_games',
        verbose_name="Sistema de Placar"
    )
    set_format = models.CharField(
        max_length=20,
        choices=SET_FORMATS,
        default=None,
        null=True,
        blank=True,
        verbose_name="Formato de Sets",
        help_text="Usado apenas em modalidades por sets. Para placar direto (Futebol, Futsal, Basquete, Handebol), deixe em branco."
    )
    team_min_players = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name="Mínimo de Atletas por Equipe")
    team_max_players = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name="Máximo de Atletas por Equipe")

    # Modelo de Disputa Sazonal (Duas Fases: Grupos / Pontos Corridos → Mata-Mata)
    season_format = models.CharField(
        max_length=20,
        choices=SEASON_FORMATS,
        default='pontos_corridos',
        verbose_name="Modelo de Disputa",
        help_text="Escolha 'Duas Fases' para realizar uma 1ª fase todos-contra-todos (com ou sem grupos) seguida de mata-mata final."
    )
    use_groups = models.BooleanField(
        default=False,
        verbose_name="Dividir 1ª Fase em Grupos?",
        help_text="Desmarcado = Grupo Único (todos contra todos). Marcado = divide os participantes em grupos (A, B, C...)."
    )
    num_groups = models.PositiveSmallIntegerField(
        default=2,
        verbose_name="Quantidade de Grupos",
        help_text="Número de grupos na 1ª fase (ex: 2, 3, 4). Usado apenas quando 'Dividir em Grupos' estiver marcado."
    )
    group_stage_turns = models.PositiveSmallIntegerField(
        default=1,
        choices=[(1, 'Turno Único (1x cada adversário)'), (2, 'Turno e Returno (2x cada adversário)')],
        verbose_name="Turnos na 1ª Fase"
    )
    knockout_stage_size = models.PositiveSmallIntegerField(
        default=8,
        choices=KNOCKOUT_SIZE_CHOICES,
        verbose_name="Tamanho da 2ª Fase (Mata-Mata)"
    )
    qualifiers_per_group = models.PositiveSmallIntegerField(
        default=2,
        verbose_name="Classificados Diretos por Grupo",
        help_text="Quantos times/atletas de cada grupo avançam diretamente para a 2ª fase."
    )
    include_best_wildcards = models.BooleanField(
        default=False,
        verbose_name="Completar vagas com Melhores Colocados (Repescagem)?",
        help_text="Marque para incluir os melhores terceiros/próximos colocados entre os grupos quando os classificados diretos não fecharem a chave."
    )
    wildcard_count = models.PositiveSmallIntegerField(
        default=0,
        verbose_name="Qtd. de Melhores Colocados (Repescagem)",
        help_text="Calculado automaticamente com base nos grupos e tamanho do mata-mata."
    )
    knockout_legs = models.PositiveSmallIntegerField(
        default=1,
        choices=KNOCKOUT_LEGS_CHOICES,
        verbose_name="Formato dos Jogos na 2ª Fase (Mata-Mata)"
    )
    knockout_final_single_leg = models.BooleanField(
        default=True,
        verbose_name="Final em Jogo Único?",
        help_text="Quando o mata-mata for Ida e Volta, define se a grande Final será em jogo único (marcado) ou também Ida e Volta (desmarcado)."
    )
    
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
    
    allow_player_scheduling = models.BooleanField(
        default=True,
        verbose_name="Atleta / Capitão pode gerenciar agendamento?",
        help_text="Define se atletas (individuais) ou capitães (equipes) podem propor e confirmar horários neste torneio. Em eliminatórios o padrão é desligado (apenas ADM)."
    )
    allow_player_results = models.BooleanField(
        default=True,
        verbose_name="Atleta / Capitão pode lançar resultados?",
        help_text="Define se atletas (individuais) ou capitães (equipes) podem lançar e aprovar placares neste torneio. Em eliminatórios o padrão é desligado (apenas ADM)."
    )
    match_duration = models.IntegerField(default=90, verbose_name="Duração estimada por jogo (minutos)", help_text="Tempo padrão usado no calendário de agendamento. Ex: 90 para 1h30min.")

    use_points_by_set = models.BooleanField(default=True, verbose_name="Habilitar Pontuação por Resultado de Sets")
    points_winner_2x0 = models.IntegerField(null=True, blank=True, default=3, verbose_name="Pontos (Vitória 2x0)")
    points_winner_2x1 = models.IntegerField(null=True, blank=True, default=2, verbose_name="Pontos (Vitória 2x1)")
    points_loser_2x1  = models.IntegerField(null=True, blank=True, default=1, verbose_name="Pontos (Derrota 2x1)")
    points_loser_2x0  = models.IntegerField(null=True, blank=True, default=0, verbose_name="Pontos (Derrota 2x0)")

    # Pontuação para Placar Direto / Esportes Coletivos
    points_team_win  = models.IntegerField(null=True, blank=True, default=3, verbose_name="Vitória")
    points_team_loss = models.IntegerField(null=True, blank=True, default=0, verbose_name="Derrota")
    points_team_draw = models.IntegerField(null=True, blank=True, default=1, verbose_name="Empate")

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
    def is_team_based(self):
        if not self.competition_type:
            return False
        if isinstance(self.competition_type, str):
            return 'equipes' in self.competition_type
        return 'equipes' in list(self.competition_type)

    @property
    def has_simples(self):
        if not self.competition_type:
            return False
        vals = self.competition_type.split(',') if isinstance(self.competition_type, str) else list(self.competition_type)
        return 'simples' in vals

    @property
    def has_duplas(self):
        if not self.competition_type:
            return False
        vals = self.competition_type.split(',') if isinstance(self.competition_type, str) else list(self.competition_type)
        return 'duplas' in vals

    @property
    def modalities_list(self):
        label_map = dict(self.COMPETITION_TYPES)
        if not self.competition_type:
            return [('simples', label_map['simples'])]
        vals = self.competition_type.split(',') if isinstance(self.competition_type, str) else list(self.competition_type)
        ordered = [k for k in ('simples', 'duplas', 'equipes') if k in vals]
        return [(k, label_map.get(k, k)) for k in ordered] or [('simples', label_map['simples'])]

    @property
    def has_multiple_modalities(self):
        return len(self.modalities_list) > 1

    @property
    def is_direct_score(self):
        return self.scoring_system == 'direct_score'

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

    def __init__(self, *args, **kwargs):
        explicit_sched = 'allow_player_scheduling' in kwargs
        explicit_res = 'allow_player_results' in kwargs
        super().__init__(*args, **kwargs)
        # Apenas na criação de uma nova instância (from_db passa args posicionais)
        if not args and self._state.adding and self.tournament_type == 'knockout':
            if not explicit_sched:
                self.allow_player_scheduling = False
            if not explicit_res:
                self.allow_player_results = False

    def __str__(self):
        return f"{self.name} - {self.club.name}"

    @property
    def is_two_phase(self):
        return self.tournament_type == 'ranking' and self.season_format == 'duas_fases'

    def validate_two_phase_config(self):
        """
        Valida matematicamente todas as combinações de Grupos x Classificados x Tamanho do Mata-Mata.
        Retorna dict com: valid, status ('ok'|'needs_wildcards'|'error'), message, direct_total, missing, next_rank, max_wildcards.
        """
        if self.season_format != 'duas_fases':
            return {
                'valid': True, 'status': 'ok', 'message': '',
                'direct_total': 0, 'missing': 0, 'next_rank': 0, 'max_wildcards': 0,
            }

        ko_size = int(self.knockout_stage_size or 8)
        if ko_size not in (4, 8, 16):
            return {
                'valid': False, 'status': 'error',
                'message': 'O tamanho da 2ª fase (Mata-Mata) deve ser 4, 8 ou 16 classificados.',
                'direct_total': 0, 'missing': 0, 'next_rank': 0, 'max_wildcards': 0,
            }

        if not self.use_groups:
            return {
                'valid': True, 'status': 'ok',
                'message': f'Grupo Único (todos contra todos): os {ko_size} melhores avançam para a 2ª fase mata-mata.',
                'direct_total': ko_size, 'missing': 0, 'next_rank': ko_size + 1, 'max_wildcards': 0,
            }

        ng = int(self.num_groups or 0)
        qpg = int(self.qualifiers_per_group or 0)
        if ng < 2:
            return {
                'valid': False, 'status': 'error',
                'message': 'Quando "Dividir 1ª Fase em Grupos" está ativo, informe pelo menos 2 grupos.',
                'direct_total': 0, 'missing': ko_size, 'next_rank': qpg + 1, 'max_wildcards': 0,
            }
        if qpg < 1:
            return {
                'valid': False, 'status': 'error',
                'message': 'Informe pelo menos 1 classificado direto por grupo.',
                'direct_total': 0, 'missing': ko_size, 'next_rank': 2, 'max_wildcards': ng,
            }

        direct_total = ng * qpg
        next_rank = qpg + 1

        if direct_total == ko_size:
            return {
                'valid': True, 'status': 'ok',
                'message': f'Configuração exata: {ng} grupos × {qpg} classificados = {direct_total} vagas para a 2ª fase.',
                'direct_total': direct_total, 'missing': 0, 'next_rank': next_rank, 'max_wildcards': ng,
            }

        if direct_total > ko_size:
            sugestao = []
            if ko_size // ng >= 1:
                sugestao.append(f'reduzir para {ko_size // ng} classificado(s) por grupo')
            next_ko = 16 if ko_size < 16 else None
            if next_ko and direct_total <= next_ko:
                sugestao.append(f'aumentar a 2ª fase para {next_ko} classificados')
            dica = f" Sugestão: {' ou '.join(sugestao)}." if sugestao else ""
            return {
                'valid': False, 'status': 'error',
                'message': f'Excesso de classificados: {ng} grupos × {qpg} por grupo = {direct_total}, mas a 2ª fase suporta {ko_size} vagas.{dica}',
                'direct_total': direct_total, 'missing': 0, 'next_rank': next_rank, 'max_wildcards': ng,
            }

        # direct_total < ko_size -> faltam vagas!
        missing = ko_size - direct_total
        if missing > ng:
            return {
                'valid': False, 'status': 'error',
                'message': (
                    f'Vagas insuficientes: {ng} grupos × {qpg} por grupo = {direct_total} classificados diretos. '
                    f'Faltam {missing} vagas para fechar {ko_size}, porém existem no máximo {ng} equipes em {next_rank}º lugar. '
                    f'Aumente os classificados por grupo, altere a quantidade de grupos ou ajuste o tamanho da 2ª fase.'
                ),
                'direct_total': direct_total, 'missing': missing, 'next_rank': next_rank, 'max_wildcards': ng,
            }

        if not self.include_best_wildcards:
            return {
                'valid': False, 'status': 'needs_wildcards',
                'message': (
                    f'Faltam {missing} vaga(s) para fechar a 2ª fase de {ko_size} classificados '
                    f'({ng} grupos × {qpg} = {direct_total}). '
                    f'Marque "Completar vagas com Melhores Colocados" para incluir os {missing} melhores {next_rank}º colocados.'
                ),
                'direct_total': direct_total, 'missing': missing, 'next_rank': next_rank, 'max_wildcards': ng,
            }

        return {
            'valid': True, 'status': 'ok',
            'message': (
                f'Configuração completa: {direct_total} diretos ({ng} grupos × {qpg}) + '
                f'{missing} melhor(es) {next_rank}º colocado(s) = {ko_size} vagas para a 2ª fase.'
            ),
            'direct_total': direct_total, 'missing': missing, 'next_rank': next_rank, 'max_wildcards': ng,
        }

    def clean(self):
        from django.core.exceptions import ValidationError
        super().clean()
        if self.season_format == 'duas_fases':
            if not self.use_groups:
                self.num_groups = 1
                self.qualifiers_per_group = int(self.knockout_stage_size or 8)
                self.include_best_wildcards = False
                self.wildcard_count = 0
            else:
                res = self.validate_two_phase_config()
                if not res['valid']:
                    raise ValidationError(res['message'])
                self.wildcard_count = res['missing'] if self.include_best_wildcards else 0
                if res['missing'] == 0:
                    self.include_best_wildcards = False
                    self.wildcard_count = 0
        else:
            self.wildcard_count = 0

    def save(self, *args, **kwargs):
        if self.scoring_system == 'direct_score':
            self.set_format = None
            self.use_points_by_set = False
        if self.season_format == 'duas_fases':
            if not self.use_groups:
                self.num_groups = 1
                self.qualifiers_per_group = int(self.knockout_stage_size or 8)
                self.include_best_wildcards = False
                self.wildcard_count = 0
            else:
                res = self.validate_two_phase_config()
                self.wildcard_count = res['missing'] if (self.include_best_wildcards and res['missing'] > 0) else 0
                if res['missing'] == 0:
                    self.include_best_wildcards = False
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
    MODALITY_CHOICES = [
        ('simples', 'Simples'),
        ('duplas', 'Duplas'),
        ('equipes', 'Equipes / Coletivo'),
    ]

    tournament = models.ForeignKey(Tournament, on_delete=models.CASCADE, related_name='categories')
    modality = models.CharField(max_length=20, choices=MODALITY_CHOICES, default='simples', verbose_name="Modalidade")
    name = models.CharField(max_length=100, verbose_name="Nome da Categoria")
    use_limited_registrations = models.BooleanField(default=False, verbose_name="Usar inscrições limitadas?")
    max_players = models.IntegerField(null=True, blank=True, verbose_name="Limite de Inscritos", help_text="Válido se a opção acima estiver marcada")
    is_finished = models.BooleanField(default=False, verbose_name="Encerrada")

    @property
    def is_doubles(self):
        return self.modality == 'duplas'

    def __str__(self):
        if self.tournament_id and self.tournament.has_multiple_modalities:
            return f"{self.tournament.name} - {self.get_modality_display()} - {self.name}"
        return f"{self.tournament.name} - {self.name}"

    def recalculate_points(self):
        tournament = self.tournament
        is_team = (
            self.players.filter(team__isnull=False).exists()
            or self.modality == 'equipes'
            or (self.modality == 'duplas' and not self.players.filter(player__isnull=False).exists())
            or (getattr(tournament, 'is_team_based', False) and self.modality != 'simples')
        )

        # Zera tudo
        for cp in self.players.all():
            cp.points = 0
            cp.matches_played = 0
            cp.wins = 0
            cp.draws = 0
            cp.losses = 0
            cp.goals_for = 0
            cp.goals_against = 0
            cp.save(update_fields=['points', 'matches_played', 'wins', 'draws', 'losses', 'goals_for', 'goals_against'])

        use_set = getattr(tournament, 'use_points_by_set', True)
        use_round = getattr(tournament, 'use_points_by_round', False)
        is_direct_score = getattr(tournament, 'is_direct_score', False)

        from django.db.models import Max
        matches_qs = self.matches.filter(stage='group') if getattr(tournament, 'is_two_phase', False) else self.matches.all()
        max_rounds_dict = matches_qs.aggregate(Max('round_number'))
        max_rounds = max_rounds_dict.get('round_number__max') or 1

        def _get_round_pts(rounds_left, is_completed, is_winner):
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

        if is_team:
            team_points = {}
            team_stats = {}
            for cp in self.players.all():
                if cp.team_id:
                    team_points[cp.team_id] = 0
                    team_stats[cp.team_id] = {
                        'wins': 0, 'draws': 0, 'losses': 0,
                        'matches_played': 0, 'goals_for': 0, 'goals_against': 0,
                        'round_points': 0,
                    }

            pts_win = tournament.points_team_win if tournament.points_team_win is not None else 3
            pts_draw = tournament.points_team_draw if tournament.points_team_draw is not None else 1
            pts_loss = tournament.points_team_loss if tournament.points_team_loss is not None else 0

            for match in matches_qs.filter(status='completed'):
                ta_id = match.team_a_id
                tb_id = match.team_b_id

                if ta_id and ta_id in team_stats:
                    team_stats[ta_id]['matches_played'] += 1
                if tb_id and tb_id in team_stats:
                    team_stats[tb_id]['matches_played'] += 1

                if is_direct_score:
                    sa = match.score_a or 0
                    sb = match.score_b or 0
                    if ta_id and ta_id in team_stats:
                        team_stats[ta_id]['goals_for'] += sa
                        team_stats[ta_id]['goals_against'] += sb
                    if tb_id and tb_id in team_stats:
                        team_stats[tb_id]['goals_for'] += sb
                        team_stats[tb_id]['goals_against'] += sa

                    if match.winner_team_id:
                        wid = match.winner_team_id
                        lid = tb_id if wid == ta_id else ta_id
                        if wid in team_stats:
                            team_stats[wid]['wins'] += 1
                            if not use_round:
                                team_points[wid] += pts_win
                        if lid in team_stats:
                            team_stats[lid]['losses'] += 1
                            if not use_round:
                                team_points[lid] += pts_loss
                    else:
                        if ta_id in team_stats:
                            team_stats[ta_id]['draws'] += 1
                            if not use_round:
                                team_points[ta_id] += pts_draw
                        if tb_id in team_stats:
                            team_stats[tb_id]['draws'] += 1
                            if not use_round:
                                team_points[tb_id] += pts_draw
                else:
                    sa = match.sets_a or 0
                    sb = match.sets_b or 0
                    if ta_id and ta_id in team_stats:
                        team_stats[ta_id]['goals_for'] += sa
                        team_stats[ta_id]['goals_against'] += sb
                    if tb_id and tb_id in team_stats:
                        team_stats[tb_id]['goals_for'] += sb
                        team_stats[tb_id]['goals_against'] += sa
                    if match.winner_team_id:
                        wid = match.winner_team_id
                        lid = tb_id if wid == ta_id else ta_id
                        if wid in team_stats:
                            team_stats[wid]['wins'] += 1
                        if lid in team_stats:
                            team_stats[lid]['losses'] += 1
                        if use_set:
                            loser_sets = sb if wid == ta_id else sa
                            if loser_sets == 0:
                                if wid in team_points: team_points[wid] += (tournament.points_winner_2x0 or 0)
                                if lid in team_points: team_points[lid] += (tournament.points_loser_2x0 or 0)
                            else:
                                if wid in team_points: team_points[wid] += (tournament.points_winner_2x1 or 0)
                                if lid in team_points: team_points[lid] += (tournament.points_loser_2x1 or 0)

            if use_round:
                for match in matches_qs.exclude(status='cancelled'):
                    ta_id = match.team_a_id
                    tb_id = match.team_b_id
                    rounds_left = max_rounds - match.round_number
                    is_completed = (match.status == 'completed')

                    if ta_id and ta_id in team_stats:
                        pts = _get_round_pts(rounds_left, is_completed, match.winner_team_id == ta_id)
                        if pts > team_stats[ta_id]['round_points']:
                            team_stats[ta_id]['round_points'] = pts
                    if tb_id and tb_id in team_stats:
                        pts = _get_round_pts(rounds_left, is_completed, match.winner_team_id == tb_id)
                        if pts > team_stats[tb_id]['round_points']:
                            team_stats[tb_id]['round_points'] = pts

                for tid, stats in team_stats.items():
                    team_points[tid] += stats['round_points']

            for cp in self.players.all():
                if cp.team_id and cp.team_id in team_stats:
                    st = team_stats[cp.team_id]
                    cp.points = team_points.get(cp.team_id, 0)
                    cp.matches_played = st['matches_played']
                    cp.wins = st['wins']
                    cp.draws = st['draws']
                    cp.losses = st['losses']
                    cp.goals_for = st['goals_for']
                    cp.goals_against = st['goals_against']
                    cp.save(update_fields=['points', 'matches_played', 'wins', 'draws', 'losses', 'goals_for', 'goals_against'])
            return

        player_points = {}
        player_stats = {}
        for cp in self.players.all():
            if cp.player_id:
                player_points[cp.player_id] = 0
                player_stats[cp.player_id] = {'wins': 0, 'losses': 0, 'matches_played': 0, 'round_points': 0}

        # Calcula pontos por sets e computa wins/losses/matches
        for match in matches_qs.filter(status='completed'):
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
            for match in matches_qs.exclude(status='cancelled'):
                pa_id = match.player_a_id
                pb_id = match.player_b_id
                rounds_left = max_rounds - match.round_number
                is_completed = (match.status == 'completed')

                if pa_id and pa_id in player_stats:
                    pts = _get_round_pts(rounds_left, is_completed, match.winner_id == pa_id)
                    if pts > player_stats[pa_id]['round_points']:
                        player_stats[pa_id]['round_points'] = pts

                if pb_id and pb_id in player_stats:
                    pts = _get_round_pts(rounds_left, is_completed, match.winner_id == pb_id)
                    if pts > player_stats[pb_id]['round_points']:
                        player_stats[pb_id]['round_points'] = pts

            for pid, stats in player_stats.items():
                player_points[pid] += stats['round_points']

        # Atualiza os jogadores
        for cp in self.players.all():
            pid = cp.player_id
            if pid and pid in player_stats:
                cp.points = player_points.get(pid, 0)
                cp.matches_played = player_stats[pid]['matches_played']
                cp.wins = player_stats[pid]['wins']
                cp.losses = player_stats[pid]['losses']
                cp.save(update_fields=['points', 'matches_played', 'wins', 'losses'])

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
        unique_together = ('tournament', 'modality', 'name')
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
    player = models.ForeignKey(Player, on_delete=models.CASCADE, null=True, blank=True, verbose_name="Atleta")
    partner = models.ForeignKey(Player, on_delete=models.CASCADE, null=True, blank=True, related_name='partner_entries', verbose_name="Parceiro (Duplas)")
    team = models.ForeignKey(Team, on_delete=models.CASCADE, null=True, blank=True, related_name='category_entries', verbose_name="Equipe")
    roster = models.ManyToManyField(Player, blank=True, related_name='tournament_rosters', verbose_name="Atletas Inscritos pela Equipe")
    fee = models.ForeignKey('TournamentFee', on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Taxa Escolhida")
    payment_status = models.CharField(max_length=20, choices=PAYMENT_STATUS_CHOICES, default='approved', verbose_name="Status do Pagamento")
    points = models.IntegerField(default=0, verbose_name="Pontos")
    matches_played = models.IntegerField(default=0, verbose_name="Jogos")
    wins = models.IntegerField(default=0, verbose_name="Vitórias")
    draws = models.IntegerField(default=0, verbose_name="Empates")
    losses = models.IntegerField(default=0, verbose_name="Derrotas")
    goals_for = models.IntegerField(default=0, verbose_name="Gols/Pontos Pró (GP)")
    goals_against = models.IntegerField(default=0, verbose_name="Gols/Pontos Contra (GC)")
    is_seed = models.BooleanField(default=False, verbose_name="Cabeça de Chave")
    seed_number = models.IntegerField(null=True, blank=True, verbose_name="Nº Cabeça de Chave")
    group_name = models.CharField(max_length=20, null=True, blank=True, verbose_name="Grupo", help_text="Ex: A, B, C, D (usado em torneios com fase de grupos).")

    # Auditoria de Consentimento (LGPD e Uso de Imagem)
    terms_accepted = models.BooleanField(default=False, verbose_name="Termos Aceitos na Inscrição")
    terms_version = models.CharField(max_length=50, blank=True, verbose_name="Versão dos Termos")
    consent_ip = models.GenericIPAddressField(null=True, blank=True, verbose_name="IP do Aceite")
    consent_date = models.DateTimeField(null=True, blank=True, verbose_name="Data/Hora do Aceite")

    @property
    def goal_difference(self):
        return (self.goals_for or 0) - (self.goals_against or 0)

    @property
    def participant_name(self):
        if self.team_id:
            return self.team.name
        if self.player_id and self.partner_id:
            return f"{self.player.name} / {self.partner.name}"
        if self.player_id:
            return self.player.name
        return "—"

    @property
    def participant_logo(self):
        if self.team_id and self.team.logo:
            return self.team.logo
        return None

    def __str__(self):
        return f"{self.participant_name} - {self.category.name}"

    class Meta:
        unique_together = ('category', 'player')
        constraints = [
            models.UniqueConstraint(
                fields=['category', 'team'],
                condition=models.Q(team__isnull=False),
                name='unique_category_team'
            ),
        ]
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

    FRIENDLY_STATUS_CHOICES = [
        ('pending_invite', 'Convite Pendente'),
        ('accepted', 'Aceito'),
        ('declined', 'Recusado'),
    ]

    STAGE_CHOICES = [
        ('group', '1ª Fase (Grupos / Pontos Corridos)'),
        ('knockout', '2ª Fase (Mata-Mata)'),
    ]

    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name='direct_matches', null=True, blank=True, verbose_name="Clube")
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, related_name='direct_matches', null=True, blank=True, verbose_name="Esporte")
    is_friendly = models.BooleanField(default=False, verbose_name="Partida Amistosa?")
    friendly_status = models.CharField(max_length=20, choices=FRIENDLY_STATUS_CHOICES, null=True, blank=True, verbose_name="Status do Convite Amistoso")
    invited_by_team = models.ForeignKey(Team, on_delete=models.SET_NULL, null=True, blank=True, related_name='sent_friendly_invites', verbose_name="Equipe Convidante")
    friendly_scoring_system = models.CharField(max_length=20, choices=Tournament.SCORING_SYSTEMS, default='direct_score', blank=True, verbose_name="Sistema de Placar (Amistoso)")
    friendly_set_format = models.CharField(max_length=20, choices=Tournament.SET_FORMATS, null=True, blank=True, verbose_name="Formato de Sets (Amistoso)")

    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name='matches', null=True, blank=True)
    tournament = models.ForeignKey(Tournament, on_delete=models.CASCADE, related_name='all_matches', null=True, blank=True)
    round_number = models.IntegerField(default=1, verbose_name="Rodada")
    player_a = models.ForeignKey(Player, on_delete=models.CASCADE, related_name='matches_as_a', null=True, blank=True)
    player_a2 = models.ForeignKey(Player, on_delete=models.SET_NULL, related_name='matches_as_a2', null=True, blank=True, verbose_name="Atleta A2 (Duplas)")
    player_b = models.ForeignKey(Player, on_delete=models.CASCADE, related_name='matches_as_b', null=True, blank=True)
    player_b2 = models.ForeignKey(Player, on_delete=models.SET_NULL, related_name='matches_as_b2', null=True, blank=True, verbose_name="Atleta B2 (Duplas)")
    team_a = models.ForeignKey(Team, on_delete=models.SET_NULL, related_name='matches_as_a', null=True, blank=True, verbose_name="Equipe A")
    team_b = models.ForeignKey(Team, on_delete=models.SET_NULL, related_name='matches_as_b', null=True, blank=True, verbose_name="Equipe B")
    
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

    # Placar Direto / Esportes Coletivos
    score_a = models.IntegerField(null=True, blank=True, verbose_name="Placar A (Gols/Pontos)")
    score_b = models.IntegerField(null=True, blank=True, verbose_name="Placar B (Gols/Pontos)")
    extra_time = models.BooleanField(default=False, verbose_name="Houve Prorrogação?")
    penalties_a = models.IntegerField(null=True, blank=True, verbose_name="Pênaltis A")
    penalties_b = models.IntegerField(null=True, blank=True, verbose_name="Pênaltis B")
    
    court = models.ForeignKey('clubs.Court', on_delete=models.SET_NULL, null=True, blank=True, related_name='matches', verbose_name="Quadra Reservada")
    scheduled_datetime = models.DateTimeField(null=True, blank=True, verbose_name="Data e Hora Agendada")
    
    next_match = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='previous_matches')
    stage = models.CharField(max_length=20, choices=STAGE_CHOICES, default='group', verbose_name="Etapa")
    group_name = models.CharField(max_length=20, null=True, blank=True, verbose_name="Grupo")
    leg = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name="Jogo (1=Ida, 2=Volta)")
    tie_match = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='paired_leg', verbose_name="Partida Pareada (Ida/Volta)")
    phase = models.CharField(max_length=50, blank=True, verbose_name="Fase")
    position_in_bracket = models.IntegerField(null=True, blank=True)
    is_bye = models.BooleanField(default=False, verbose_name="Jogo BYE (Avanço Automático)")
    winner = models.ForeignKey(Player, on_delete=models.SET_NULL, null=True, blank=True, related_name='won_matches')
    winner_2 = models.ForeignKey(Player, on_delete=models.SET_NULL, null=True, blank=True, related_name='won_matches_as_partner', verbose_name="Vencedor 2 (Duplas)")
    winner_team = models.ForeignKey(Team, on_delete=models.SET_NULL, null=True, blank=True, related_name='won_matches', verbose_name="Equipe Vencedora")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')

    @property
    def is_doubles_match(self):
        if self.player_a2_id or self.player_b2_id:
            return True
        if self.category_id and getattr(self.category, 'modality', None) == 'duplas':
            return True
        return False

    @property
    def all_player_ids(self):
        return {pid for pid in (self.player_a_id, self.player_a2_id, self.player_b_id, self.player_b2_id) if pid}

    @property
    def is_team_match(self):
        if self.team_a_id or self.team_b_id:
            return True
        if self.category_id and getattr(self.category, 'modality', None) == 'simples':
            return False
        if self.category_id and getattr(self.category, 'modality', None) == 'duplas' and not (self.player_a_id or self.player_b_id):
            return True
        if self.tournament_id and self.tournament.is_team_based:
            return True
        return False

    @property
    def effective_club(self):
        if self.tournament_id:
            return self.tournament.club
        if self.club_id:
            return self.club
        if self.team_a_id:
            return self.team_a.club
        return None

    @property
    def effective_department(self):
        if self.tournament_id and self.tournament.department_id:
            return self.tournament.department
        if self.department_id:
            return self.department
        if self.team_a_id and self.team_a.department_id:
            return self.team_a.department
        return None

    @property
    def effective_scoring_system(self):
        if self.tournament_id:
            return self.tournament.scoring_system or 'sets_games'
        return self.friendly_scoring_system or 'direct_score'

    @property
    def effective_set_format(self):
        if self.tournament_id:
            return self.tournament.set_format
        return self.friendly_set_format

    @property
    def effective_sets_to_win(self):
        fmt = self.effective_set_format
        if fmt in Tournament.FIVE_SET_FORMATS:
            return 3
        if fmt in Tournament.SINGLE_SET_FORMATS:
            return 1
        return 2

    @property
    def effective_max_sets(self):
        stw = self.effective_sets_to_win
        if stw == 3:
            return 5
        if stw == 1:
            return 1
        return 3

    @property
    def effective_set_format_label(self):
        if self.tournament_id and self.tournament.set_format:
            return (self.tournament.get_set_format_display() or '').split('–')[0].strip()
        if self.friendly_set_format:
            return (self.get_friendly_set_format_display() or '').split('–')[0].strip()
        return ''

    @property
    def can_captains_schedule(self):
        if self.is_friendly:
            if self.effective_club:
                return self.effective_club.allow_friendly_scheduling
            return True
        if self.tournament_id:
            return bool(self.tournament.allow_player_scheduling)
        return False

    @property
    def can_captains_report_result(self):
        if self.is_friendly:
            if self.effective_club:
                return self.effective_club.allow_friendly_results
            return True
        if self.tournament_id:
            return bool(self.tournament.allow_player_results)
        return False

    @property
    def participant_a_name(self):
        if self.team_a_id:
            return self.team_a.name
        if self.player_a_id and self.player_a2_id:
            return f"{self.player_a.name} / {self.player_a2.name}"
        if self.player_a_id:
            return self.player_a.name
        return "TBD"

    @property
    def participant_b_name(self):
        if self.team_b_id:
            return self.team_b.name
        if self.player_b_id and self.player_b2_id:
            return f"{self.player_b.name} / {self.player_b2.name}"
        if self.player_b_id:
            return self.player_b.name
        return "TBD"

    @property
    def participant_a_logo(self):
        if self.team_a_id and self.team_a.logo:
            return self.team_a.logo
        return None

    @property
    def participant_b_logo(self):
        if self.team_b_id and self.team_b.logo:
            return self.team_b.logo
        return None

    @property
    def proposed_result_summary(self):
        """Resumo estruturado e legível de proposed_result_json (vencedor, placar e parciais)."""
        pj = self.proposed_result_json
        if not isinstance(pj, dict) or not pj:
            return None

        name_a = self.participant_a_name
        name_b = self.participant_b_name

        if pj.get('wo_a'):
            return {
                'headline': f"Vitória de {name_b} por W.O.",
                'scoreline': f"{name_b} venceu por W.O. sobre {name_a}",
                'partials': [],
                'inline_text': f"Vitória de {name_b} por W.O. (sobre {name_a})",
            }
        if pj.get('wo_b'):
            return {
                'headline': f"Vitória de {name_a} por W.O.",
                'scoreline': f"{name_a} venceu por W.O. sobre {name_b}",
                'partials': [],
                'inline_text': f"Vitória de {name_a} por W.O. (sobre {name_b})",
            }

        # Placar direto (Gols / Pontos)
        if pj.get('score_a') is not None and pj.get('score_b') is not None:
            sa, sb = int(pj['score_a']), int(pj['score_b'])
            pa, pb = pj.get('penalties_a'), pj.get('penalties_b')
            scoreline = f"{name_a} {sa} x {sb} {name_b}"
            if pa is not None and pb is not None:
                pa, pb = int(pa), int(pb)
                scoreline += f" (Pênaltis {pa}-{pb})"
            if sa > sb:
                headline = f"Vitória de {name_a} ({sa} x {sb})"
            elif sb > sa:
                headline = f"Vitória de {name_b} ({sb} x {sa})"
            elif pa is not None and pb is not None and pa != pb:
                win_name = name_a if pa > pb else name_b
                headline = f"Vitória de {win_name} nos pênaltis ({sa} x {sb} • Pên. {pa}-{pb})"
            else:
                headline = f"Empate ({sa} x {sb})"
            return {
                'headline': headline,
                'scoreline': scoreline,
                'partials': [],
                'inline_text': f"{headline} — {scoreline}",
            }

        # Placar por Sets (calcula sets a partir das parciais mesmo em payloads antigos)
        partials = []
        raw_partials = []
        calc_a = 0
        calc_b = 0
        for idx in range(1, 6):
            va = pj.get(f'set{idx}_a')
            vb = pj.get(f'set{idx}_b')
            if va is not None and vb is not None:
                va_i, vb_i = int(va), int(vb)
                partials.append(f"{idx}º Set: {va_i}-{vb_i}")
                raw_partials.append(f"{va_i}-{vb_i}")
                if va_i > vb_i:
                    calc_a += 1
                elif vb_i > va_i:
                    calc_b += 1

        sets_a = int(pj['sets_a']) if pj.get('sets_a') is not None else calc_a
        sets_b = int(pj['sets_b']) if pj.get('sets_b') is not None else calc_b
        if not partials and pj.get('sets_a') is None and pj.get('sets_b') is None:
            return None

        scoreline = f"{name_a} {sets_a} x {sets_b} {name_b}"
        if sets_a > sets_b:
            headline = f"Vitória de {name_a} ({sets_a} x {sets_b})"
        elif sets_b > sets_a:
            headline = f"Vitória de {name_b} ({sets_b} x {sets_a})"
        else:
            headline = f"Empate ({sets_a} x {sets_b})"

        partials_str = f" • Parciais: {' | '.join(raw_partials)}" if raw_partials else ""
        return {
            'headline': headline,
            'scoreline': scoreline,
            'partials': partials,
            'inline_text': f"{headline}{partials_str}",
        }

    @property
    def score_display(self):
        if self.effective_scoring_system == 'direct_score':
            if self.wo_a:
                return "W.O. (B)"
            if self.wo_b:
                return "W.O. (A)"
            if self.score_a is not None and self.score_b is not None:
                base = f"{self.score_a} x {self.score_b}"
                if self.penalties_a is not None and self.penalties_b is not None:
                    base += f" ({self.penalties_a}-{self.penalties_b} pên.)"
                elif self.extra_time:
                    base += " (prorr.)"
                return base
            return ""
        if self.sets_a is not None and self.sets_b is not None:
            return f"{self.sets_a} x {self.sets_b}"
        return ""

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
        pa = self.participant_a_name
        pb = self.participant_b_name
        prefix = "[Amistoso] " if self.is_friendly else ""
        return f"{prefix}{pa} vs {pb}"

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

        if self.tournament_id:
            if not self.club_id:
                self.club_id = self.tournament.club_id
            if not self.department_id and self.tournament.department_id:
                self.department_id = self.tournament.department_id
        elif self.is_friendly and not self.club_id and self.team_a_id:
            self.club_id = self.team_a.club_id
            if not self.department_id and self.team_a.department_id:
                self.department_id = self.team_a.department_id

        scoring = self.effective_scoring_system

        if scoring == 'direct_score' and not self.is_bye:
            if self.wo_a:
                self.status = 'completed'
                self.winner_team = self.team_b
                self.winner = self.player_b
            elif self.wo_b:
                self.status = 'completed'
                self.winner_team = self.team_a
                self.winner = self.player_a
            elif self.score_a is not None and self.score_b is not None:
                self.status = 'completed'
                if self.score_a > self.score_b:
                    self.winner_team = self.team_a
                    self.winner = self.player_a
                elif self.score_b > self.score_a:
                    self.winner_team = self.team_b
                    self.winner = self.player_b
                else:
                    if self.penalties_a is not None and self.penalties_b is not None and self.penalties_a != self.penalties_b:
                        self.winner_team = self.team_a if self.penalties_a > self.penalties_b else self.team_b
                        self.winner = self.player_a if self.penalties_a > self.penalties_b else self.player_b
                    else:
                        self.winner_team = None
                        self.winner = None
            elif self.status != 'cancelled':
                self.status = 'pending'
                self.winner_team = None
                self.winner = None
        else:
            # Auto-calcula sets_a e sets_b com base nos games/pontos por set, se preenchidos
            has_games = any(v is not None for v in [
                self.set1_a, self.set1_b, self.set2_a, self.set2_b,
                self.set3_a, self.set3_b, self.set4_a, self.set4_b,
                self.set5_a, self.set5_b
            ])

            sa = self.sets_a or 0
            sb = self.sets_b or 0

            sets_to_win = self.effective_sets_to_win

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

            # Lógica Automática de Status e Vencedor baseada no Formato do Torneio ou Amistoso por Sets
            if (self.tournament or self.is_friendly) and not self.is_bye:
                friendly_decided = bool(
                    self.is_friendly and not self.tournament and not self.friendly_set_format
                    and sa != sb and (sa > 0 or sb > 0)
                )
                if sa >= sets_to_win or sb >= sets_to_win or friendly_decided:
                    self.status = 'completed'
                    self.winner = self.player_a if sa > sb else self.player_b
                    if self.team_a_id or self.team_b_id:
                        self.winner_team = self.team_a if sa > sb else self.team_b
                elif self.status != 'cancelled':
                    self.status = 'pending'
                    self.winner = None
                    self.winner_team = None
                
        if self.status == 'completed' and self.winner_id and not self.winner_2_id:
            if self.winner_id == self.player_a_id and self.player_a2_id:
                self.winner_2_id = self.player_a2_id
            elif self.winner_id == self.player_b_id and self.player_b2_id:
                self.winner_2_id = self.player_b2_id
        elif self.status != 'completed':
            self.winner_2 = None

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

class MatchGoalScorer(models.Model):
    match = models.ForeignKey(Match, on_delete=models.CASCADE, related_name='goal_scorers', verbose_name="Partida")
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name='goal_events', verbose_name="Equipe")
    player = models.ForeignKey(Player, on_delete=models.CASCADE, related_name='goal_events', verbose_name="Atleta")
    goals_or_points = models.PositiveSmallIntegerField(default=1, verbose_name="Gols / Pontos")
    assists = models.PositiveSmallIntegerField(default=0, verbose_name="Assistências")
    yellow_cards = models.PositiveSmallIntegerField(default=0, verbose_name="Cartões Amarelos")
    red_cards = models.PositiveSmallIntegerField(default=0, verbose_name="Cartões Vermelhos")

    def __str__(self):
        return f"{self.player.name} ({self.team.name}) — {self.goals_or_points} pts/gols"

    class Meta:
        verbose_name = "Súmula / Artilheiro da Partida"
        verbose_name_plural = "Súmula / Artilheiros da Partida"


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
    """
    Quando um jogo do mata-mata é finalizado, avança o vencedor (atleta ou equipe)
    para a próxima fase automaticamente — suportando Jogo Único e Ida e Volta (Placar Agregado).
    """
    if instance.status != 'completed' or not instance.next_match_id or instance.position_in_bracket is None:
        return

    next_m = instance.next_match
    pos = instance.position_in_bracket
    winner_team_id = None
    winner_player_id = None
    winner_player2_id = None

    if instance.leg in (1, 2):
        # Confronto Ida e Volta: só avança quando ambos os jogos (Ida e Volta) estiverem finalizados
        if instance.leg == 2 and instance.tie_match_id:
            leg1 = instance.tie_match
            leg2 = instance
        else:
            leg1 = instance
            leg2 = instance.paired_leg.first()
        if not leg1 or not leg2 or leg1.status != 'completed' or leg2.status != 'completed':
            return

        is_team = bool(leg1.team_a_id or leg1.team_b_id)
        is_direct = (leg1.effective_scoring_system == 'direct_score')

        if is_team:
            id_a, id_b = leg1.team_a_id, leg1.team_b_id
            if not id_a or not id_b:
                return
            totals = {id_a: 0, id_b: 0}
            for lg in (leg1, leg2):
                s_a = (lg.score_a or 0) if is_direct else (lg.sets_a or 0)
                s_b = (lg.score_b or 0) if is_direct else (lg.sets_b or 0)
                if lg.team_a_id in totals:
                    totals[lg.team_a_id] += s_a
                if lg.team_b_id in totals:
                    totals[lg.team_b_id] += s_b
            if totals[id_a] > totals[id_b]:
                winner_team_id = id_a
            elif totals[id_b] > totals[id_a]:
                winner_team_id = id_b
            else:
                # Empate no agregado: decide nos pênaltis do jogo de volta
                if leg2.penalties_a is not None and leg2.penalties_b is not None and leg2.penalties_a != leg2.penalties_b:
                    winner_team_id = leg2.team_a_id if leg2.penalties_a > leg2.penalties_b else leg2.team_b_id
                else:
                    return
        else:
            id_a, id_b = leg1.player_a_id, leg1.player_b_id
            if not id_a or not id_b:
                return
            totals = {id_a: 0, id_b: 0}
            for lg in (leg1, leg2):
                s_a = (lg.score_a or 0) if is_direct else (lg.sets_a or 0)
                s_b = (lg.score_b or 0) if is_direct else (lg.sets_b or 0)
                if lg.player_a_id in totals:
                    totals[lg.player_a_id] += s_a
                if lg.player_b_id in totals:
                    totals[lg.player_b_id] += s_b
            if totals[id_a] > totals[id_b]:
                winner_player_id = id_a
                winner_player2_id = leg1.player_a2_id
            elif totals[id_b] > totals[id_a]:
                winner_player_id = id_b
                winner_player2_id = leg1.player_b2_id
            else:
                if leg2.penalties_a is not None and leg2.penalties_b is not None and leg2.penalties_a != leg2.penalties_b:
                    if leg2.penalties_a > leg2.penalties_b:
                        winner_player_id = leg2.player_a_id
                        winner_player2_id = leg2.player_a2_id
                    else:
                        winner_player_id = leg2.player_b_id
                        winner_player2_id = leg2.player_b2_id
                else:
                    return
    else:
        winner_team_id = instance.winner_team_id
        winner_player_id = instance.winner_id
        if winner_player_id:
            if instance.winner_2_id:
                winner_player2_id = instance.winner_2_id
            elif winner_player_id == instance.player_a_id:
                winner_player2_id = instance.player_a2_id
            elif winner_player_id == instance.player_b_id:
                winner_player2_id = instance.player_b2_id

    next_leg2 = next_m.paired_leg.first()
    if winner_team_id:
        if pos % 2 != 0:
            if next_m.team_a_id != winner_team_id:
                Match.objects.filter(pk=next_m.pk).update(team_a_id=winner_team_id)
            if next_leg2 and next_leg2.team_b_id != winner_team_id:
                Match.objects.filter(pk=next_leg2.pk).update(team_b_id=winner_team_id)
        else:
            if next_m.team_b_id != winner_team_id:
                Match.objects.filter(pk=next_m.pk).update(team_b_id=winner_team_id)
            if next_leg2 and next_leg2.team_a_id != winner_team_id:
                Match.objects.filter(pk=next_leg2.pk).update(team_a_id=winner_team_id)
    elif winner_player_id:
        if pos % 2 != 0:
            if next_m.player_a_id != winner_player_id or next_m.player_a2_id != winner_player2_id:
                Match.objects.filter(pk=next_m.pk).update(player_a_id=winner_player_id, player_a2_id=winner_player2_id)
            if next_leg2 and (next_leg2.player_b_id != winner_player_id or next_leg2.player_b2_id != winner_player2_id):
                Match.objects.filter(pk=next_leg2.pk).update(player_b_id=winner_player_id, player_b2_id=winner_player2_id)
        else:
            if next_m.player_b_id != winner_player_id or next_m.player_b2_id != winner_player2_id:
                Match.objects.filter(pk=next_m.pk).update(player_b_id=winner_player_id, player_b2_id=winner_player2_id)
            if next_leg2 and (next_leg2.player_a_id != winner_player_id or next_leg2.player_a2_id != winner_player2_id):
                Match.objects.filter(pk=next_leg2.pk).update(player_a_id=winner_player_id, player_a2_id=winner_player2_id)


@receiver(post_save, sender=Match)
def auto_trigger_second_phase(sender, instance, **kwargs):
    """
    Em torneios sazonais de Duas Fases, assim que o último jogo da 1ª fase é finalizado,
    gera automaticamente o chaveamento da 2ª fase (Mata-Mata) caso ainda não tenha sido criado.
    """
    if instance.status != 'completed' or instance.stage != 'group':
        return
    if not instance.category_id or not instance.tournament_id:
        return
    try:
        tournament = instance.tournament
        if not getattr(tournament, 'is_two_phase', False):
            return
        from .services import check_and_generate_second_phase
        check_and_generate_second_phase(instance.category, auto=True)
    except Exception:
        pass


@receiver(post_save, sender=Player)
def sync_player_legacy_department(sender, instance, **kwargs):
    if instance.department_id:
        instance.departments.add(instance.department_id)


@receiver(post_save, sender=CategoryPlayer)
def sync_player_department_from_category(sender, instance, **kwargs):
    try:
        dept_id = instance.category.tournament.department_id
        if not dept_id:
            return
        if instance.player_id:
            instance.player.departments.add(dept_id)
        if instance.partner_id:
            instance.partner.departments.add(dept_id)
    except Exception:
        pass


@receiver(post_save, sender=TeamMember)
def sync_player_department_from_team_member(sender, instance, **kwargs):
    try:
        dept_id = instance.team.department_id
        if dept_id and instance.player_id:
            instance.player.departments.add(dept_id)
    except Exception:
        pass
