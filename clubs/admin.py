from django.contrib import admin, messages
from .models import (
    Club, Department, Player, Team, TeamMember,
    Tournament, RankingTournament, KnockoutTournament,
    Category, CategoryPlayer, Match, MatchGoalScorer, Court, TournamentFee
)
import openpyxl

from django import forms
from django.utils.safestring import mark_safe

class ClubScopedAdminMixin:
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        
        model_name = self.model.__name__
        from django.db.models import Q
        
        # Acesso via clube direto OU via departamento do clube
        club_access = Q(club__administrators=request.user) | Q(club__departments__administrators=request.user)
        dept_access = Q(department__administrators=request.user)
        
        if model_name == 'Club':
            return qs.filter(
                Q(administrators=request.user) | Q(departments__administrators=request.user)
            ).distinct()
        elif model_name == 'Department':
            return qs.filter(
                Q(administrators=request.user) | Q(club__administrators=request.user) | Q(club__departments__administrators=request.user)
            ).distinct()
        elif model_name in ['Player', 'Team', 'Tournament', 'RankingTournament', 'KnockoutTournament']:
            return qs.filter(club_access | dept_access).distinct()
        elif model_name == 'TeamMember':
            return qs.filter(
                Q(team__club__administrators=request.user) |
                Q(team__club__departments__administrators=request.user) |
                Q(team__department__administrators=request.user)
            ).distinct()
        elif model_name == 'PlayerLinkRequest':
            return qs.filter(
                Q(club__administrators=request.user) |
                Q(club__departments__administrators=request.user) |
                Q(player__department__administrators=request.user)
            ).distinct()
        elif model_name == 'Court':
            return qs.filter(club_access | dept_access).distinct()
        elif model_name == 'Category':
            return qs.filter(
                Q(tournament__club__administrators=request.user) |
                Q(tournament__club__departments__administrators=request.user) |
                Q(tournament__department__administrators=request.user)
            ).distinct()
        elif model_name == 'Match':
            return qs.filter(
                Q(tournament__club__administrators=request.user) |
                Q(tournament__club__departments__administrators=request.user) |
                Q(tournament__department__administrators=request.user) |
                Q(club__administrators=request.user) |
                Q(club__departments__administrators=request.user)
            ).distinct()
        elif model_name == 'MatchGoalScorer':
            return qs.filter(
                Q(team__club__administrators=request.user) |
                Q(team__club__departments__administrators=request.user)
            ).distinct()
        elif model_name == 'CategoryPlayer':
            return qs.filter(
                Q(category__tournament__club__administrators=request.user) |
                Q(category__tournament__club__departments__administrators=request.user) |
                Q(category__tournament__department__administrators=request.user)
            ).distinct()
        return qs

    def has_module_permission(self, request):
        return request.user.is_superuser or request.user.is_staff

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser or request.user.is_staff

    def has_add_permission(self, request):
        return request.user.is_superuser or request.user.is_staff

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser or request.user.is_staff

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser or request.user.is_staff

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if not request.user.is_superuser:
            from django.db.models import Q
            from .models import Department
            if db_field.name == "club":
                kwargs["queryset"] = Club.objects.filter(Q(administrators=request.user) | Q(departments__administrators=request.user)).distinct()
            elif db_field.name == "department":
                kwargs["queryset"] = Department.objects.filter(Q(administrators=request.user) | Q(club__administrators=request.user)).distinct()
            elif db_field.name == "tournament":
                kwargs["queryset"] = Tournament.objects.filter(Q(club__administrators=request.user) | Q(department__administrators=request.user)).distinct()
            elif db_field.name == "category":
                kwargs["queryset"] = Category.objects.filter(Q(tournament__club__administrators=request.user) | Q(tournament__department__administrators=request.user)).distinct()
            elif db_field.name in ["player", "player_a", "player_b", "winner", "captain"]:
                kwargs["queryset"] = Player.objects.filter(Q(club__administrators=request.user) | Q(department__administrators=request.user)).distinct()
            elif db_field.name in ["team", "team_a", "team_b", "winner_team", "invited_by_team"]:
                kwargs["queryset"] = Team.objects.filter(Q(club__administrators=request.user) | Q(department__administrators=request.user)).distinct()
            elif db_field.name == "user":
                from django.contrib.auth.models import User
                kwargs["queryset"] = User.objects.filter(
                    Q(player_profiles__club__administrators=request.user) | 
                    Q(player_profiles__department__administrators=request.user) |
                    Q(id=request.user.id)
                ).distinct()
                
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

class ClubForm(forms.ModelForm):
    class Meta:
        model = Club
        exclude = ('administrators',)
        widgets = {
            'background_color': forms.TextInput(attrs={'type': 'color'}),
            'overlay_color': forms.TextInput(attrs={'type': 'color'}),
            'highlight_color': forms.TextInput(attrs={'type': 'color'}),
            'title_color': forms.TextInput(attrs={'type': 'color'}),
            'subtitle_color': forms.TextInput(attrs={'type': 'color'}),
            'weekday_open': forms.TimeInput(attrs={'type': 'time'}),
            'weekday_close': forms.TimeInput(attrs={'type': 'time'}),
            'saturday_open': forms.TimeInput(attrs={'type': 'time'}),
            'saturday_close': forms.TimeInput(attrs={'type': 'time'}),
            'sunday_open': forms.TimeInput(attrs={'type': 'time'}),
            'sunday_close': forms.TimeInput(attrs={'type': 'time'}),
            'card_image_size': forms.NumberInput(attrs={'type': 'range', 'min': '10', 'max': '300', 'step': '1'}),
            'logo_size': forms.NumberInput(attrs={'type': 'range', 'min': '10', 'max': '300', 'step': '1'}),
        }

class ClubAdministratorsInline(admin.TabularInline):
    model = Club.administrators.through
    extra = 1
    verbose_name = "Administrador"
    verbose_name_plural = "Lista de Administradores Cadastrados"
    
    readonly_fields = ('editar_usuario',)
    
    def editar_usuario(self, instance):
        from django.utils.html import format_html
        if instance and instance.user_id:
            return format_html('<a href="/admin/auth/user/{}/change/" target="_blank">Abrir cadastro de {}</a>', instance.user_id, instance.user.username)
        return "Salve para ver opções"
    editar_usuario.short_description = "Ajustar Senha"

@admin.register(Club)
class ClubAdmin(ClubScopedAdminMixin, admin.ModelAdmin):
    class Media:
        js = ('admin/js/card_preview_v2.js',)
        
    form = ClubForm
    list_display = ('name', 'created_at')
    search_fields = ('name',)
    inlines = [ClubAdministratorsInline]
    
    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser

    
    fieldsets = (
        ('Informações Básicas', {
            'fields': ('name', 'website', 'description', 'address', 'rules_pdf', 'has_departments')
        }),
        ('Controle de Acesso', {
            'fields': ('allow_visitors',),
            'description': 'Defina quem pode visualizar as páginas públicas deste clube.'
        }),
        ('Amistosos entre Equipes', {
            'fields': ('allow_friendly_matches', 'allow_friendly_scheduling', 'allow_friendly_results'),
            'description': 'Configure se equipes podem criar amistosos e se capitães podem agendar quadra/horário e lançar resultados.'
        }),
        ('Horários de Funcionamento', {
            'fields': (
                ('weekday_open', 'weekday_close'),
                ('saturday_open', 'saturday_close'),
                ('sunday_open', 'sunday_close'),
            )
        }),
        ('Configurações Visuais Globais', {
            'fields': ('favicon', 'logo', 'logo_size', 'card_image', 'card_image_size', 'background_image', 'background_video', 'background_color', 'overlay_color', 'overlay_opacity', 'highlight_color', 'title_color', 'subtitle_color')
        }),
        ('Marca d\'Água', {
            'fields': ('watermark_image', 'watermark_position', 'watermark_opacity', 'watermark_size_percent')
        }),
    )

    def get_fieldsets(self, request, obj=None):
        import copy
        fieldsets = copy.deepcopy(list(self.fieldsets))
        
        if request.user.is_superuser:
            fields = list(fieldsets[0][1]['fields'])
            if 'is_visible' not in fields:
                fields.insert(1, 'is_visible')
            fieldsets[0][1]['fields'] = tuple(fields)
            
        return tuple(fieldsets)

@admin.register(Court)
class CourtAdmin(ClubScopedAdminMixin, admin.ModelAdmin):
    list_display = ('name', 'club', 'department', 'is_ranking_court', 'is_knockout_court', 'is_friendly_court')
    list_filter = (('club', admin.RelatedOnlyFieldListFilter), ('department', admin.RelatedOnlyFieldListFilter), 'is_ranking_court', 'is_knockout_court', 'is_friendly_court')
    search_fields = ('name', 'department__name')


class TeamMemberInline(admin.TabularInline):
    model = TeamMember
    extra = 1
    autocomplete_fields = ()


@admin.register(Team)
class TeamAdmin(ClubScopedAdminMixin, admin.ModelAdmin):
    list_display = ('name', 'team_type', 'club', 'department', 'captain', 'members_count', 'is_active', 'created_at')
    list_filter = ('team_type', ('club', admin.RelatedOnlyFieldListFilter), ('department', admin.RelatedOnlyFieldListFilter), 'is_active')
    search_fields = ('name', 'captain__name')
    readonly_fields = ('invite_code', 'created_at')
    inlines = [TeamMemberInline]

    def members_count(self, obj):
        return obj.team_memberships.count()
    members_count.short_description = "Atletas"

@admin.register(Player)
class PlayerAdmin(ClubScopedAdminMixin, admin.ModelAdmin):
    search_fields = ('name',)
    list_filter = (
        ('club', admin.RelatedOnlyFieldListFilter),
        ('departments', admin.RelatedOnlyFieldListFilter),
        ('categoryplayer__category__tournament', admin.RelatedOnlyFieldListFilter),
    )
    filter_horizontal = ('departments',)

    def esportes_display(self, obj):
        names = [d.name for d in obj.departments.all()]
        if not names and obj.department_id:
            names = [obj.department.name]
        return ', '.join(names) if names else '—'
    esportes_display.short_description = "Esportes"
    
    def get_list_display(self, request):
        return ('name', 'club', 'esportes_display', 'user')

    def get_queryset(self, request):
        # Chama super() para aplicar o filtro basico do ClubScopedAdminMixin
        qs = super().get_queryset(request)
        
        if request.user.is_superuser:
            return qs.prefetch_related('departments', 'categoryplayer_set__category__tournament')
            
        from django.db.models import Q
        user_clubs = request.user.managed_clubs.all()
        user_depts = request.user.managed_departments.all()
        
        # A mixin base ja filtrou por clube/departamento
        # Mas para garantir que vemos jogadores com playerlinkrequest aprovado,
        # vamos aplicar um OR extra apenas para seguranca
        return qs.filter(
            Q(id__in=qs.values_list('id', flat=True)) | 
            Q(playerlinkrequest__club__in=user_clubs, playerlinkrequest__status='approved') |
            Q(playerlinkrequest__club__departments__in=user_depts, playerlinkrequest__status='approved')
        ).distinct().prefetch_related('categoryplayer_set__category__tournament')
    @admin.action(description="Mesclar atletas selecionados")
    def merge_players(self, request, queryset):
        if 'apply_merge' in request.POST:
            primary_id = request.POST.get('primary_player_id')
            if not primary_id:
                messages.error(request, "Nenhum atleta principal selecionado.")
                return
            
            try:
                primary_player = queryset.get(id=primary_id)
            except Player.DoesNotExist:
                messages.error(request, "O atleta selecionado não está no conjunto original.")
                return
            
            other_players = queryset.exclude(id=primary_id)
            if not other_players.exists():
                messages.warning(request, "Apenas um atleta selecionado ou mesclagem não necessária.")
                return
                
            from django.db import transaction
            from .models import Match, CategoryPlayer
            
            try:
                with transaction.atomic():
                    for duplicate in other_players:
                        # 1. Matches
                        Match.objects.filter(player_a=duplicate).update(player_a=primary_player)
                        Match.objects.filter(player_b=duplicate).update(player_b=primary_player)
                        Match.objects.filter(winner=duplicate).update(winner=primary_player)
                        Match.objects.filter(proposed_by=duplicate).update(proposed_by=primary_player)
                        Match.objects.filter(reported_by=duplicate).update(reported_by=primary_player)
                        
                        # 2. CategoryPlayer
                        dup_categories = CategoryPlayer.objects.filter(player=duplicate)
                        for dup_cp in dup_categories:
                            primary_cp = CategoryPlayer.objects.filter(player=primary_player, category=dup_cp.category).first()
                            
                            if primary_cp:
                                # Opção A: Somar os dados
                                primary_cp.points += dup_cp.points
                                primary_cp.matches_played += dup_cp.matches_played
                                primary_cp.wins += dup_cp.wins
                                primary_cp.losses += dup_cp.losses
                                primary_cp.save()
                                dup_cp.delete()
                            else:
                                dup_cp.player = primary_player
                                dup_cp.save()
                                
                        # 3. Excluir o registro duplicado de Player
                        duplicate.delete()
                        
                messages.success(request, f"Atletas mesclados com sucesso no registro definitivo: {primary_player.name}")
            except Exception as e:
                messages.error(request, f"Erro ao mesclar atletas: {str(e)}")
            
            return
            
        # Se apply_merge não está no POST, renderiza o template intermediário
        from django.shortcuts import render
        return render(request, 'admin/clubs/player/merge.html', context={
            'players': queryset,
            'opts': self.model._meta,
            'title': 'Mesclar Atletas',
        })
        
    actions = ['merge_players']

class CategoryInline(admin.TabularInline):
    model = Category
    extra = 1
    fields = ('modality', 'name', 'use_limited_registrations', 'max_players', 'is_finished', 'inscritos_panel')
    readonly_fields = ('inscritos_panel',)

    def get_queryset(self, request):
        from django.db.models import Count, Q
        return (
            super()
            .get_queryset(request)
            .annotate(
                _real_matches_count=Count(
                    'matches',
                    filter=Q(matches__is_bye=False) & ~Q(matches__status='cancelled'),
                    distinct=True,
                )
            )
            .prefetch_related(
                'players__player',
                'players__partner',
                'players__team__captain',
                'players__team__team_memberships__player',
            )
        )

    def inscritos_panel(self, obj):
        from django.urls import reverse
        from django.utils.html import format_html, format_html_join

        if not obj or not obj.pk:
            return mark_safe('<span style="opacity:.6;font-size:12px;">Salve o torneio para ver/editar inscritos</span>')

        entries = sorted(
            list(obj.players.all()),
            key=lambda cp: (
                cp.group_name or 'ZZZ',
                0 if cp.is_seed else 1,
                cp.seed_number or 999,
                (cp.participant_name or '').lower(),
            ),
        )
        total = len(entries)
        matches_count = getattr(obj, '_real_matches_count', None)
        if matches_count is None:
            matches_count = obj.matches.filter(is_bye=False).exclude(status='cancelled').count()

        cat_url = reverse('admin:clubs_category_change', args=[obj.pk])
        t_model_name = 'rankingtournament' if obj.tournament.tournament_type == 'ranking' else 'knockouttournament'
        options_url = reverse(f'admin:clubs_{t_model_name}_cat_options', args=[obj.tournament_id, obj.pk])
        add_url = reverse(f'admin:clubs_{t_model_name}_cat_add_participant', args=[obj.tournament_id, obj.pk])
        matches_url = reverse(f'admin:clubs_{t_model_name}_cat_matches', args=[obj.tournament_id, obj.pk])

        rows_html = []
        for idx, cp in enumerate(entries, start=1):
            cp_url = reverse('admin:clubs_categoryplayer_change', args=[cp.pk])
            edit_url = reverse(f'admin:clubs_{t_model_name}_cat_edit_participant', args=[obj.tournament_id, obj.pk, cp.pk])
            remove_url = reverse(f'admin:clubs_{t_model_name}_cat_remove_participant', args=[obj.tournament_id, obj.pk, cp.pk])

            grp_btn = format_html(
                '<button type="button" class="cat-badge-group" data-edit-url="{}" data-group="{}" '
                'title="Clique para definir ou alterar o grupo" style="cursor:pointer;padding:1px 7px;border-radius:4px;'
                'border:1px solid {};background:{};color:{};font-size:11px;font-weight:600;white-space:nowrap;">{}</button>',
                edit_url,
                cp.group_name or '',
                'rgba(99,102,241,.45)' if cp.group_name else 'rgba(148,163,184,.25)',
                'rgba(99,102,241,.22)' if cp.group_name else 'rgba(148,163,184,.08)',
                '#a5b4fc' if cp.group_name else 'rgba(203,213,225,.65)',
                f'Grupo {cp.group_name}' if cp.group_name else '+ Grupo',
            )

            seed_lbl = (f'★ CS #{cp.seed_number}' if cp.seed_number else '★ CS') if cp.is_seed else '☆ CS'
            seed_btn = format_html(
                '<button type="button" class="cat-badge-seed" data-edit-url="{}" data-is-seed="{}" '
                'title="Clique para marcar/desmarcar Cabeça de Chave" style="cursor:pointer;padding:1px 7px;border-radius:4px;'
                'border:1px solid {};background:{};color:{};font-size:11px;font-weight:600;white-space:nowrap;">{}</button>',
                edit_url,
                '1' if cp.is_seed else '0',
                'rgba(245,158,11,.5)' if cp.is_seed else 'rgba(148,163,184,.25)',
                'rgba(245,158,11,.22)' if cp.is_seed else 'rgba(148,163,184,.08)',
                '#fbbf24' if cp.is_seed else 'rgba(203,213,225,.6)',
                seed_lbl,
            )

            is_approved = (cp.payment_status == 'approved')
            pay_btn = format_html(
                '<button type="button" class="cat-badge-payment" data-edit-url="{}" data-status="{}" '
                'title="Clique para alternar Confirmada / Pendente" style="cursor:pointer;padding:1px 7px;border-radius:4px;'
                'border:1px solid {};background:{};color:{};font-size:11px;font-weight:600;white-space:nowrap;">{}</button>',
                edit_url,
                cp.payment_status or 'approved',
                'rgba(16,185,129,.4)' if is_approved else 'rgba(239,68,68,.45)',
                'rgba(16,185,129,.14)' if is_approved else 'rgba(239,68,68,.18)',
                '#6ee7b7' if is_approved else '#fca5a5',
                '✓ Confirmada' if is_approved else cp.get_payment_status_display(),
            )

            sub_info = ''
            roster_btn = ''
            entity_link = ''
            if cp.team_id:
                team_url = reverse('admin:clubs_team_change', args=[cp.team_id])
                roster_url = reverse(f'admin:clubs_{t_model_name}_team_roster', args=[obj.tournament_id, cp.team_id])
                roster_add_url = reverse(f'admin:clubs_{t_model_name}_team_roster_add', args=[obj.tournament_id, cp.team_id])
                members = [m.player.name for m in cp.team.team_memberships.all() if m.player_id]
                if not members and cp.team.captain_id:
                    members = [cp.team.captain.name]
                if members:
                    sub_info = format_html(
                        '<span class="cat-team-members-text" style="font-size:12px;opacity:.78;">— {}</span>',
                        ', '.join(members),
                    )
                else:
                    sub_info = mark_safe(
                        '<span class="cat-team-members-text" style="font-size:12px;color:#fbbf24;">⚠ Sem atletas vinculados</span>'
                    )
                is_dupla_ctx = (obj.modality == 'duplas' or cp.team.team_type == 'dupla')
                lbl_btn = 'Editar Dupla' if is_dupla_ctx else 'Editar Equipe'
                roster_btn = format_html(
                    '<button type="button" class="cat-team-roster-btn" data-team-id="{}" '
                    'data-roster-url="{}" data-roster-add-url="{}" '
                    'style="cursor:pointer;padding:3px 9px;border-radius:5px;background:rgba(16,185,129,.16);'
                    'border:1px solid rgba(16,185,129,.4);font-size:12px;font-weight:600;color:#6ee7b7;white-space:nowrap;">'
                    '👥 Elenco</button>',
                    cp.team_id,
                    roster_url,
                    roster_add_url,
                )
                entity_link = format_html(
                    '<a href="{}" style="padding:3px 9px;border-radius:5px;background:rgba(56,189,248,.14);'
                    'border:1px solid rgba(56,189,248,.35);font-size:12px;font-weight:600;color:#38bdf8;'
                    'text-decoration:none;white-space:nowrap;">✏ {}</a>',
                    team_url,
                    lbl_btn,
                )
            elif cp.player_id:
                player_url = reverse('admin:clubs_player_change', args=[cp.player_id])
                entity_link = format_html(
                    '<a href="{}" style="padding:3px 9px;border-radius:5px;background:rgba(56,189,248,.14);'
                    'border:1px solid rgba(56,189,248,.35);font-size:12px;font-weight:600;color:#38bdf8;'
                    'text-decoration:none;white-space:nowrap;">✏ Atleta</a>',
                    player_url,
                )

            rows_html.append(format_html(
                '<div class="cat-inscrito-wrap" data-cp-id="{}" style="border-bottom:1px solid rgba(255,255,255,.07);">'
                '<div class="cat-inscrito-row" style="display:flex;align-items:center;justify-content:space-between;gap:12px;'
                'padding:7px 14px;width:100%;box-sizing:border-box;flex-wrap:wrap;">'
                '<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;min-width:0;flex:1;">'
                '<span class="cat-row-idx" style="font-size:11px;opacity:.5;min-width:22px;font-variant-numeric:tabular-nums;">#{}</span>'
                '<span style="font-weight:600;font-size:13px;">{}</span>'
                '{} {} {} {}'
                '</div>'
                '<div style="display:flex;align-items:center;gap:6px;flex-shrink:0;">'
                '{} {}'
                '<a href="{}" style="padding:3px 8px;border-radius:5px;background:rgba(148,163,184,.14);'
                'border:1px solid rgba(148,163,184,.3);font-size:12px;color:#cbd5e1;'
                'text-decoration:none;white-space:nowrap;" title="Abrir tela avançada da inscrição">⚙</a>'
                '<button type="button" class="cat-remove-participant" data-remove-url="{}" data-name="{}" '
                'title="Remover da categoria" style="cursor:pointer;padding:3px 8px;border-radius:5px;'
                'background:rgba(239,68,68,.14);border:1px solid rgba(239,68,68,.35);color:#fca5a5;'
                'font-size:12px;font-weight:700;line-height:1.2;">✕</button>'
                '</div>'
                '</div>'
                '<div class="cat-team-roster-panel" style="display:none;padding:8px 14px 10px 44px;background:rgba(15,23,42,.45);border-top:1px dashed rgba(148,163,184,.2);"></div>'
                '</div>',
                cp.pk,
                idx,
                cp.participant_name,
                grp_btn,
                seed_btn,
                pay_btn,
                sub_info,
                roster_btn,
                entity_link,
                cp_url,
                remove_url,
                cp.participant_name,
            ))

        if not rows_html:
            items_markup = mark_safe(
                '<div class="cat-empty-msg" style="padding:10px 14px;font-size:12px;opacity:.65;">'
                'Nenhum participante inscrito nesta categoria ainda.'
                '</div>'
            )
        else:
            items_markup = format_html_join('', '{}', ((r,) for r in rows_html))

        part_noun = 'Dupla' if obj.modality == 'duplas' else ('Equipe' if obj.modality == 'equipes' else 'Participante')
        return format_html(
            '<div style="display:flex;align-items:center;gap:6px;flex-wrap:nowrap;">'
            '<button type="button" class="cat-inscritos-toggle" data-cat-id="{}" '
            'style="cursor:pointer;display:inline-flex;align-items:center;gap:5px;'
            'padding:4px 9px;border-radius:6px;background:rgba(148,163,184,.14);'
            'border:1px solid rgba(148,163,184,.32);color:inherit;font-size:12px;font-weight:600;white-space:nowrap;">'
            '👥 <span class="cat-toggle-count">{}</span> inscrito(s) <span class="cat-chev" style="opacity:.75;">▾</span>'
            '</button>'
            '<button type="button" class="cat-matches-toggle" data-cat-id="{}" data-matches-url="{}" data-cat-label="{}" '
            'style="cursor:pointer;display:inline-flex;align-items:center;gap:5px;'
            'padding:4px 9px;border-radius:6px;background:rgba(16,185,129,.14);'
            'border:1px solid rgba(16,185,129,.38);color:#6ee7b7;font-size:12px;font-weight:600;white-space:nowrap;">'
            '🎾 <span class="cat-matches-count">{}</span> jogo(s) <span class="cat-mchev" style="opacity:.8;">▾</span>'
            '</button>'
            '<a href="{}" title="Abrir página avançada da categoria" style="display:inline-flex;align-items:center;gap:4px;padding:4px 8px;border-radius:6px;'
            'background:rgba(59,130,246,.18);border:1px solid rgba(59,130,246,.42);color:#60a5fa;'
            'font-size:12px;font-weight:600;text-decoration:none;white-space:nowrap;">'
            '✏</a>'
            '<template class="cat-inscritos-tpl">'
            '<div class="cat-inscritos-drawer-box" data-cat-id="{}" data-options-url="{}" data-add-url="{}" data-modality="{}" data-part-noun="{}" '
            'style="width:100%;box-sizing:border-box;border:1px solid rgba(148,163,184,.28);'
            'border-left:3px solid #3b82f6;border-radius:8px;background:rgba(15,23,42,.55);overflow:hidden;">'
            '<div style="display:flex;align-items:center;justify-content:space-between;gap:12px;'
            'padding:7px 14px;background:rgba(59,130,246,.12);border-bottom:1px solid rgba(148,163,184,.2);">'
            '<span style="font-size:12px;font-weight:700;color:#93c5fd;">👥 Inscritos — {} (<span class="cat-header-count">{}</span>)</span>'
            '<span style="font-size:11px;opacity:.75;">Dica: clique em Grupo, ★ CS, ✓ Confirmada ou 👥 Elenco para editar na hora</span>'
            '</div>'
            '<div class="cat-inscritos-list">{}</div>'
            '<div class="cat-add-footer" style="padding:8px 14px;background:rgba(255,255,255,.02);">'
            '<button type="button" class="cat-open-add-btn" '
            'style="cursor:pointer;background:none;border:none;padding:2px 0;color:#4ade80;'
            'font-size:12.5px;font-weight:700;display:inline-flex;align-items:center;gap:5px;">'
            '+ Adicionar outro(a) {}</button>'
            '<div class="cat-add-form" style="display:none;margin-top:8px;align-items:center;gap:8px;flex-wrap:wrap;">'
            '<input type="text" class="cat-add-filter" placeholder="🔍 Filtrar ou digitar novo nome..." '
            'style="height:30px;padding:0 10px;border-radius:5px;border:1px solid rgba(148,163,184,.35);'
            'background:rgba(15,23,42,.75);color:inherit;font-size:12px;width:210px;">'
            '<select class="cat-add-select" style="height:30px;padding:0 8px;border-radius:5px;'
            'border:1px solid rgba(148,163,184,.35);background:rgba(15,23,42,.9);color:inherit;'
            'font-size:12px;min-width:220px;max-width:320px;">'
            '<option value="">Carregando...</option>'
            '</select>'
            '<input type="text" class="cat-add-group" placeholder="Grupo (opc.)" '
            'style="height:30px;padding:0 8px;border-radius:5px;border:1px solid rgba(148,163,184,.35);'
            'background:rgba(15,23,42,.75);color:inherit;font-size:12px;width:90px;">'
            '<label style="display:inline-flex;align-items:center;gap:5px;font-size:12px;cursor:pointer;margin:0;">'
            '<input type="checkbox" class="cat-add-seed"> Cabeça de Chave</label>'
            '<button type="button" class="cat-confirm-add-btn" '
            'style="cursor:pointer;height:30px;padding:0 12px;border-radius:5px;border:1px solid #22c55e;'
            'background:#16a34a;color:#fff;font-size:12px;font-weight:700;">✔ Adicionar</button>'
            '<button type="button" class="cat-create-new-btn" style="display:none;cursor:pointer;height:30px;padding:0 12px;'
            'border-radius:5px;border:1px solid #38bdf8;background:rgba(14,165,233,.25);color:#7dd3fc;'
            'font-size:12px;font-weight:700;">+ Cadastrar e Inscrever</button>'
            '<button type="button" class="cat-cancel-add-btn" '
            'style="cursor:pointer;height:30px;padding:0 10px;border-radius:5px;border:1px solid rgba(148,163,184,.35);'
            'background:transparent;color:inherit;font-size:12px;">Cancelar</button>'
            '<span class="cat-add-msg" style="font-size:12px;"></span>'
            '</div>'
            '</div>'
            '</div>'
            '</template>'
            '</div>',
            obj.pk,
            total,
            obj.pk,
            matches_url,
            f"{obj.get_modality_display()} - {obj.name}",
            matches_count,
            cat_url,
            obj.pk,
            options_url,
            add_url,
            obj.modality,
            part_noun,
            f"{obj.get_modality_display()} - {obj.name}",
            total,
            items_markup,
            part_noun,
        )
    inscritos_panel.short_description = "Inscritos e Jogos"

class TournamentFeeInline(admin.TabularInline):
    model = TournamentFee
    extra = 1

class TournamentAdmin(ClubScopedAdminMixin, admin.ModelAdmin):
    change_form_template = 'admin/clubs/tournament/change_form.html'

    class Media:
        js = ('admin/js/tournament_admin.js',)
    list_display = ('name', 'club', 'tournament_type', 'is_active', 'is_finished')
    list_filter = (('club', admin.RelatedOnlyFieldListFilter), 'tournament_type', 'is_active')
    search_fields = ('name',)
    inlines = [CategoryInline, TournamentFeeInline]

    def get_urls(self):
        from django.urls import path
        urls = super().get_urls()
        info = self.opts.app_label, self.opts.model_name
        custom_urls = [
            path(
                '<path:object_id>/gerar-chaves/',
                self.admin_site.admin_view(self._view_gerar_chaves),
                name='%s_%s_gerar_chaves' % info,
            ),
            path(
                '<path:object_id>/gerar-programacao/',
                self.admin_site.admin_view(self._view_gerar_programacao),
                name='%s_%s_gerar_programacao' % info,
            ),
            path(
                '<path:object_id>/gerar-tudo/',
                self.admin_site.admin_view(self._view_gerar_chaves_e_programacao),
                name='%s_%s_gerar_tudo' % info,
            ),
            path(
                '<path:object_id>/gerar-rodadas/',
                self.admin_site.admin_view(self._view_gerar_rodadas),
                name='%s_%s_gerar_rodadas' % info,
            ),
            path(
                '<path:object_id>/gerar-segunda-fase/',
                self.admin_site.admin_view(self._view_gerar_segunda_fase),
                name='%s_%s_gerar_segunda_fase' % info,
            ),
            path(
                '<path:object_id>/categoria/<int:cat_id>/opcoes-participantes/',
                self.admin_site.admin_view(self._view_cat_options),
                name='%s_%s_cat_options' % info,
            ),
            path(
                '<path:object_id>/categoria/<int:cat_id>/adicionar-participante/',
                self.admin_site.admin_view(self._view_cat_add_participant),
                name='%s_%s_cat_add_participant' % info,
            ),
            path(
                '<path:object_id>/categoria/<int:cat_id>/remover-participante/<int:cp_id>/',
                self.admin_site.admin_view(self._view_cat_remove_participant),
                name='%s_%s_cat_remove_participant' % info,
            ),
            path(
                '<path:object_id>/categoria/<int:cat_id>/editar-inscricao/<int:cp_id>/',
                self.admin_site.admin_view(self._view_cat_edit_participant),
                name='%s_%s_cat_edit_participant' % info,
            ),
            path(
                '<path:object_id>/equipe/<int:team_id>/elenco/',
                self.admin_site.admin_view(self._view_team_roster),
                name='%s_%s_team_roster' % info,
            ),
            path(
                '<path:object_id>/equipe/<int:team_id>/elenco/adicionar/',
                self.admin_site.admin_view(self._view_team_roster_add),
                name='%s_%s_team_roster_add' % info,
            ),
            path(
                '<path:object_id>/equipe/<int:team_id>/elenco/remover/<int:player_id>/',
                self.admin_site.admin_view(self._view_team_roster_remove),
                name='%s_%s_team_roster_remove' % info,
            ),
            path(
                '<path:object_id>/categoria/<int:cat_id>/partidas/',
                self.admin_site.admin_view(self._view_cat_matches),
                name='%s_%s_cat_matches' % info,
            ),
            path(
                '<path:object_id>/categoria/<int:cat_id>/partidas/<int:match_id>/salvar/',
                self.admin_site.admin_view(self._view_cat_match_save),
                name='%s_%s_cat_match_save' % info,
            ),
        ]
        return custom_urls + urls

    def _view_cat_options(self, request, object_id, cat_id):
        from django.http import JsonResponse
        tournament = self.get_queryset(request).filter(pk=object_id).first()
        if not tournament or not self.has_change_permission(request, tournament):
            return JsonResponse({'ok': False, 'error': 'Sem permissão.'}, status=403)
        cat = Category.objects.filter(pk=cat_id, tournament=tournament).first()
        if not cat:
            return JsonResponse({'ok': False, 'error': 'Categoria não encontrada.'}, status=404)

        is_team = cat.modality in ('duplas', 'equipes')
        if is_team:
            enrolled_ids = set(cat.players.filter(team__isnull=False).values_list('team_id', flat=True))
            teams = (
                Team.objects.filter(club=tournament.club)
                .exclude(pk__in=enrolled_ids)
                .prefetch_related('team_memberships__player')
                .select_related('captain')
                .order_by('name')
            )
            items = []
            for tm in teams:
                members = [m.player.name for m in tm.team_memberships.all() if m.player_id]
                if not members and tm.captain_id:
                    members = [tm.captain.name]
                extra = ', '.join(members) if members else 'Sem atletas'
                items.append({'id': tm.pk, 'name': tm.name, 'extra': extra})
        else:
            enrolled_ids = set(cat.players.filter(player__isnull=False).values_list('player_id', flat=True))
            players = (
                Player.objects.filter(club=tournament.club)
                .exclude(pk__in=enrolled_ids)
                .order_by('name')
            )
            items = [{'id': p.pk, 'name': p.name, 'extra': ''} for p in players]

        return JsonResponse({'ok': True, 'modality': cat.modality, 'is_team': is_team, 'items': items})

    def _view_cat_add_participant(self, request, object_id, cat_id):
        from django.http import JsonResponse
        from django.urls import reverse
        if request.method != 'POST':
            return JsonResponse({'ok': False, 'error': 'Método inválido.'}, status=405)
        tournament = self.get_queryset(request).filter(pk=object_id).first()
        if not tournament or not self.has_change_permission(request, tournament):
            return JsonResponse({'ok': False, 'error': 'Sem permissão.'}, status=403)
        cat = Category.objects.filter(pk=cat_id, tournament=tournament).first()
        if not cat:
            return JsonResponse({'ok': False, 'error': 'Categoria não encontrada.'}, status=404)

        pid_raw = (request.POST.get('participant_id') or '').strip()
        new_name = (request.POST.get('new_name') or '').strip()
        group_name = (request.POST.get('group_name') or '').strip().upper()[:20] or None
        is_seed = request.POST.get('is_seed') in ('1', 'true', 'on', 'True')

        if not pid_raw.isdigit() and not new_name:
            return JsonResponse({'ok': False, 'error': 'Selecione um participante ou digite um novo nome.'}, status=400)

        info = self.opts.app_label, self.opts.model_name
        is_team = cat.modality in ('duplas', 'equipes')
        roster_url = ''
        roster_add_url = ''
        team_id = None

        if is_team:
            if pid_raw.isdigit():
                tm = Team.objects.filter(pk=int(pid_raw), club=tournament.club).prefetch_related('team_memberships__player').select_related('captain').first()
                if not tm:
                    return JsonResponse({'ok': False, 'error': 'Equipe/Dupla não encontrada neste clube.'}, status=404)
            else:
                tm = Team.objects.filter(club=tournament.club, name__iexact=new_name).prefetch_related('team_memberships__player').select_related('captain').first()
                if not tm:
                    tm = Team.objects.create(
                        club=tournament.club,
                        department=tournament.department,
                        name=new_name,
                        team_type='dupla' if cat.modality == 'duplas' else 'equipe',
                    )
            cp, created = CategoryPlayer.objects.get_or_create(
                category=cat,
                team=tm,
                defaults={'payment_status': 'approved', 'group_name': group_name, 'is_seed': is_seed},
            )
            if not created:
                return JsonResponse({'ok': False, 'error': 'Já está inscrito nesta categoria.'}, status=400)
            members = [m.player.name for m in tm.team_memberships.all() if m.player_id]
            if not members and tm.captain_id:
                members = [tm.captain.name]
            sub_text = ', '.join(members)
            sub_missing = not bool(members)
            entity_url = reverse('admin:clubs_team_change', args=[tm.pk])
            entity_label = 'Editar Dupla' if (cat.modality == 'duplas' or tm.team_type == 'dupla') else 'Editar Equipe'
            team_id = tm.pk
            roster_url = reverse('admin:%s_%s_team_roster' % info, args=[tournament.pk, tm.pk])
            roster_add_url = reverse('admin:%s_%s_team_roster_add' % info, args=[tournament.pk, tm.pk])
        else:
            if pid_raw.isdigit():
                pl = Player.objects.filter(pk=int(pid_raw), club=tournament.club).first()
                if not pl:
                    return JsonResponse({'ok': False, 'error': 'Atleta não encontrado neste clube.'}, status=404)
            else:
                pl = Player.objects.filter(club=tournament.club, name__iexact=new_name).first()
                if not pl:
                    pl = Player.objects.create(
                        club=tournament.club,
                        department=tournament.department,
                        name=new_name,
                    )
            cp, created = CategoryPlayer.objects.get_or_create(
                category=cat,
                player=pl,
                defaults={'payment_status': 'approved', 'group_name': group_name, 'is_seed': is_seed},
            )
            if not created:
                return JsonResponse({'ok': False, 'error': 'Este atleta já está inscrito nesta categoria.'}, status=400)
            sub_text = ''
            sub_missing = False
            entity_url = reverse('admin:clubs_player_change', args=[pl.pk])
            entity_label = 'Atleta'

        edit_url = reverse('admin:%s_%s_cat_edit_participant' % info, args=[tournament.pk, cat.pk, cp.pk])
        remove_url = reverse('admin:%s_%s_cat_remove_participant' % info, args=[tournament.pk, cat.pk, cp.pk])
        cp_url = reverse('admin:clubs_categoryplayer_change', args=[cp.pk])
        cat_count = cat.players.count()
        t_count = CategoryPlayer.objects.filter(category__tournament=tournament, payment_status='approved').count()

        return JsonResponse({
            'ok': True,
            'cat_count': cat_count,
            'tournament_count': t_count,
            'entry': {
                'cp_id': cp.pk,
                'team_id': team_id,
                'name': cp.participant_name,
                'group_name': cp.group_name or '',
                'is_seed': bool(cp.is_seed),
                'seed_number': cp.seed_number,
                'payment_status': cp.payment_status,
                'payment_status_display': cp.get_payment_status_display(),
                'sub_text': sub_text,
                'sub_missing': sub_missing,
                'entity_url': entity_url,
                'entity_label': entity_label,
                'cp_url': cp_url,
                'edit_url': edit_url,
                'remove_url': remove_url,
                'roster_url': roster_url,
                'roster_add_url': roster_add_url,
            },
        })

    def _view_cat_edit_participant(self, request, object_id, cat_id, cp_id):
        from django.http import JsonResponse
        if request.method != 'POST':
            return JsonResponse({'ok': False, 'error': 'Método inválido.'}, status=405)
        tournament = self.get_queryset(request).filter(pk=object_id).first()
        if not tournament or not self.has_change_permission(request, tournament):
            return JsonResponse({'ok': False, 'error': 'Sem permissão.'}, status=403)
        cat = Category.objects.filter(pk=cat_id, tournament=tournament).first()
        if not cat:
            return JsonResponse({'ok': False, 'error': 'Categoria não encontrada.'}, status=404)
        cp = CategoryPlayer.objects.filter(pk=cp_id, category=cat).first()
        if not cp:
            return JsonResponse({'ok': False, 'error': 'Inscrição não encontrada.'}, status=404)

        update_fields = []
        if 'is_seed' in request.POST:
            cp.is_seed = request.POST.get('is_seed') in ('1', 'true', 'on', 'True')
            if not cp.is_seed:
                cp.seed_number = None
                update_fields.append('seed_number')
            update_fields.append('is_seed')
        if 'group_name' in request.POST:
            cp.group_name = (request.POST.get('group_name') or '').strip().upper()[:20] or None
            update_fields.append('group_name')
        if 'payment_status' in request.POST:
            st = (request.POST.get('payment_status') or '').strip()
            valid_statuses = {c[0] for c in CategoryPlayer.PAYMENT_STATUS_CHOICES}
            if st in valid_statuses:
                cp.payment_status = st
                update_fields.append('payment_status')
        if update_fields:
            cp.save(update_fields=list(dict.fromkeys(update_fields)))

        t_count = CategoryPlayer.objects.filter(category__tournament=tournament, payment_status='approved').count()
        return JsonResponse({
            'ok': True,
            'is_seed': bool(cp.is_seed),
            'seed_number': cp.seed_number,
            'group_name': cp.group_name or '',
            'payment_status': cp.payment_status,
            'payment_status_display': cp.get_payment_status_display(),
            'tournament_count': t_count,
        })

    def _serialize_team_roster(self, tournament, team):
        from django.urls import reverse
        info = self.opts.app_label, self.opts.model_name
        memberships = list(
            TeamMember.objects.filter(team=team).select_related('player').order_by('-role', 'player__name')
        )
        member_player_ids = set()
        members_list = []
        for m in memberships:
            member_player_ids.add(m.player_id)
            members_list.append({
                'player_id': m.player_id,
                'name': m.player.name,
                'is_captain': (m.role == 'captain' or team.captain_id == m.player_id),
                'remove_url': reverse('admin:%s_%s_team_roster_remove' % info, args=[tournament.pk, team.pk, m.player_id]),
            })
        if team.captain_id and team.captain_id not in member_player_ids:
            member_player_ids.add(team.captain_id)
            members_list.insert(0, {
                'player_id': team.captain_id,
                'name': team.captain.name,
                'is_captain': True,
                'remove_url': reverse('admin:%s_%s_team_roster_remove' % info, args=[tournament.pk, team.pk, team.captain_id]),
            })

        avail = list(
            Player.objects.filter(club=tournament.club)
            .exclude(pk__in=member_player_ids)
            .order_by('name')
            .values('id', 'name')
        )
        summary_text = ', '.join(m['name'] for m in members_list)
        return {
            'ok': True,
            'team_id': team.pk,
            'team_name': team.name,
            'members': members_list,
            'available_players': avail,
            'summary_text': summary_text,
            'is_empty': len(members_list) == 0,
        }

    def _view_team_roster(self, request, object_id, team_id):
        from django.http import JsonResponse
        tournament = self.get_queryset(request).filter(pk=object_id).first()
        if not tournament or not self.has_change_permission(request, tournament):
            return JsonResponse({'ok': False, 'error': 'Sem permissão.'}, status=403)
        team = Team.objects.filter(pk=team_id, club=tournament.club).select_related('captain').first()
        if not team:
            return JsonResponse({'ok': False, 'error': 'Equipe/Dupla não encontrada.'}, status=404)
        return JsonResponse(self._serialize_team_roster(tournament, team))

    def _view_team_roster_add(self, request, object_id, team_id):
        from django.http import JsonResponse
        if request.method != 'POST':
            return JsonResponse({'ok': False, 'error': 'Método inválido.'}, status=405)
        tournament = self.get_queryset(request).filter(pk=object_id).first()
        if not tournament or not self.has_change_permission(request, tournament):
            return JsonResponse({'ok': False, 'error': 'Sem permissão.'}, status=403)
        team = Team.objects.filter(pk=team_id, club=tournament.club).select_related('captain').first()
        if not team:
            return JsonResponse({'ok': False, 'error': 'Equipe/Dupla não encontrada.'}, status=404)

        pid_raw = (request.POST.get('player_id') or '').strip()
        new_name = (request.POST.get('new_player_name') or '').strip()
        if pid_raw.isdigit():
            pl = Player.objects.filter(pk=int(pid_raw), club=tournament.club).first()
            if not pl:
                return JsonResponse({'ok': False, 'error': 'Atleta não encontrado.'}, status=404)
        elif new_name:
            pl = Player.objects.filter(club=tournament.club, name__iexact=new_name).first()
            if not pl:
                pl = Player.objects.create(club=tournament.club, department=tournament.department, name=new_name)
        else:
            return JsonResponse({'ok': False, 'error': 'Selecione ou digite o nome do atleta.'}, status=400)

        is_first = not team.captain_id and not TeamMember.objects.filter(team=team).exists()
        role = 'captain' if is_first else 'player'
        TeamMember.objects.get_or_create(team=team, player=pl, defaults={'role': role})
        if is_first:
            team.captain = pl
            team.save(update_fields=['captain'])

        return JsonResponse(self._serialize_team_roster(tournament, team))

    def _view_team_roster_remove(self, request, object_id, team_id, player_id):
        from django.http import JsonResponse
        if request.method != 'POST':
            return JsonResponse({'ok': False, 'error': 'Método inválido.'}, status=405)
        tournament = self.get_queryset(request).filter(pk=object_id).first()
        if not tournament or not self.has_change_permission(request, tournament):
            return JsonResponse({'ok': False, 'error': 'Sem permissão.'}, status=403)
        team = Team.objects.filter(pk=team_id, club=tournament.club).select_related('captain').first()
        if not team:
            return JsonResponse({'ok': False, 'error': 'Equipe/Dupla não encontrada.'}, status=404)

        TeamMember.objects.filter(team=team, player_id=player_id).delete()
        if team.captain_id == player_id:
            next_mem = TeamMember.objects.filter(team=team).select_related('player').first()
            team.captain = next_mem.player if next_mem else None
            team.save(update_fields=['captain'])
            if next_mem:
                next_mem.role = 'captain'
                next_mem.save(update_fields=['role'])

        return JsonResponse(self._serialize_team_roster(tournament, team))

    def _serialize_category_matches(self, tournament, cat):
        from django.urls import reverse
        from django.utils import timezone
        info = self.opts.app_label, self.opts.model_name
        flag_filters = {}
        if tournament.tournament_type == 'ranking':
            flag_filters['is_ranking_court'] = True
        else:
            flag_filters['is_knockout_court'] = True
        courts = list(
            Court.for_context(tournament.club, department=tournament.department, **flag_filters)
            .order_by('name')
            .values('id', 'name')
        )
        if not courts:
            courts = list(Court.objects.filter(club=tournament.club).order_by('name').values('id', 'name'))

        qs = (
            Match.objects.filter(category=cat, tournament=tournament, is_bye=False)
            .exclude(status='cancelled')
            .select_related('player_a', 'player_a2', 'player_b', 'player_b2', 'team_a', 'team_b', 'court')
            .order_by('stage', 'group_name', 'round_number', 'position_in_bracket', 'id')
        )
        matches_data = []
        for m in qs:
            sched_str = ''
            if m.scheduled_datetime:
                sched_str = timezone.localtime(m.scheduled_datetime).strftime('%Y-%m-%dT%H:%M')
            winner_side = ''
            if m.winner_team_id:
                if m.winner_team_id == m.team_a_id:
                    winner_side = 'a'
                elif m.winner_team_id == m.team_b_id:
                    winner_side = 'b'
            elif m.winner_id:
                if m.winner_id == m.player_a_id:
                    winner_side = 'a'
                elif m.winner_id == m.player_b_id:
                    winner_side = 'b'

            has_a = bool(m.team_a_id or m.player_a_id)
            has_b = bool(m.team_b_id or m.player_b_id)
            matches_data.append({
                'id': m.pk,
                'stage': m.stage,
                'group_name': m.group_name or '',
                'round_number': m.round_number,
                'phase': m.phase or f'Rodada {m.round_number}',
                'participant_a': m.participant_a_name,
                'participant_b': m.participant_b_name,
                'has_both': has_a and has_b,
                'status': m.status,
                'status_display': m.get_status_display(),
                'winner_side': winner_side,
                'score_a': '' if m.score_a is None else m.score_a,
                'score_b': '' if m.score_b is None else m.score_b,
                'penalties_a': '' if m.penalties_a is None else m.penalties_a,
                'penalties_b': '' if m.penalties_b is None else m.penalties_b,
                'sets_a': '' if m.sets_a is None else m.sets_a,
                'sets_b': '' if m.sets_b is None else m.sets_b,
                'set1_a': '' if m.set1_a is None else m.set1_a,
                'set1_b': '' if m.set1_b is None else m.set1_b,
                'set2_a': '' if m.set2_a is None else m.set2_a,
                'set2_b': '' if m.set2_b is None else m.set2_b,
                'set3_a': '' if m.set3_a is None else m.set3_a,
                'set3_b': '' if m.set3_b is None else m.set3_b,
                'set4_a': '' if m.set4_a is None else m.set4_a,
                'set4_b': '' if m.set4_b is None else m.set4_b,
                'set5_a': '' if m.set5_a is None else m.set5_a,
                'set5_b': '' if m.set5_b is None else m.set5_b,
                'wo_a': bool(m.wo_a),
                'wo_b': bool(m.wo_b),
                'court_id': m.court_id or '',
                'scheduled_local': sched_str,
                'admin_url': reverse('admin:clubs_match_change', args=[m.pk]),
                'save_url': reverse('admin:%s_%s_cat_match_save' % info, args=[tournament.pk, cat.pk, m.pk]),
            })
        sets_to_win = tournament.sets_to_win
        if tournament.is_direct_score:
            format_label = 'Placar Direto (Gols / Pontos)'
        else:
            raw_fmt = (tournament.get_set_format_display() or 'Melhor de 3 Sets').split('–')[0].strip()
            set_word = 'set' if sets_to_win == 1 else 'sets'
            format_label = f'{raw_fmt} — vence com {sets_to_win} {set_word}'
        return {
            'ok': True,
            'is_direct_score': tournament.is_direct_score,
            'is_knockout': tournament.tournament_type == 'knockout',
            'sets_to_win': sets_to_win,
            'format_label': format_label,
            'courts': courts,
            'matches': matches_data,
            'matches_count': len(matches_data),
        }

    def _view_cat_matches(self, request, object_id, cat_id):
        from django.http import JsonResponse
        tournament = self.get_queryset(request).filter(pk=object_id).first()
        if not tournament or not self.has_change_permission(request, tournament):
            return JsonResponse({'ok': False, 'error': 'Sem permissão.'}, status=403)
        cat = Category.objects.filter(pk=cat_id, tournament=tournament).first()
        if not cat:
            return JsonResponse({'ok': False, 'error': 'Categoria não encontrada.'}, status=404)
        return JsonResponse(self._serialize_category_matches(tournament, cat))

    def _view_cat_match_save(self, request, object_id, cat_id, match_id):
        from datetime import datetime
        from django.http import JsonResponse
        from django.utils import timezone
        if request.method != 'POST':
            return JsonResponse({'ok': False, 'error': 'Método inválido.'}, status=405)
        tournament = self.get_queryset(request).filter(pk=object_id).first()
        if not tournament or not self.has_change_permission(request, tournament):
            return JsonResponse({'ok': False, 'error': 'Sem permissão.'}, status=403)
        cat = Category.objects.filter(pk=cat_id, tournament=tournament).first()
        if not cat:
            return JsonResponse({'ok': False, 'error': 'Categoria não encontrada.'}, status=404)
        match = Match.objects.filter(pk=match_id, category=cat, tournament=tournament).first()
        if not match:
            return JsonResponse({'ok': False, 'error': 'Partida não encontrada.'}, status=404)

        def _opt_int(key):
            raw = (request.POST.get(key) or '').strip()
            if raw == '':
                return None
            try:
                return int(raw)
            except ValueError:
                return None

        # 1. Agendamento (Quadra e Data/Hora)
        if 'court_id' in request.POST:
            cid = (request.POST.get('court_id') or '').strip()
            if cid.isdigit():
                court = Court.objects.filter(pk=int(cid), club=tournament.club).first()
                match.court = court
            else:
                match.court = None
        if 'scheduled_local' in request.POST:
            dt_raw = (request.POST.get('scheduled_local') or '').strip()
            if dt_raw:
                try:
                    naive = datetime.strptime(dt_raw, '%Y-%m-%dT%H:%M')
                    match.scheduled_datetime = timezone.make_aware(naive, timezone.get_current_timezone())
                    match.schedule_status = 'agendado'
                except ValueError:
                    return JsonResponse({'ok': False, 'error': 'Data/hora inválida.'}, status=400)
            else:
                match.scheduled_datetime = None
                match.schedule_status = 'nao_agendado'

        # 2. Placar / Sets / W.O.
        wo_val = (request.POST.get('wo') or '').strip()
        match.wo_a = (wo_val == 'a')
        match.wo_b = (wo_val == 'b')

        if tournament.is_direct_score:
            match.score_a = _opt_int('score_a')
            match.score_b = _opt_int('score_b')
            match.penalties_a = _opt_int('penalties_a')
            match.penalties_b = _opt_int('penalties_b')
        else:
            match.sets_a = _opt_int('sets_a')
            match.sets_b = _opt_int('sets_b')
            for i in (1, 2, 3, 4, 5):
                if f'set{i}_a' in request.POST:
                    setattr(match, f'set{i}_a', _opt_int(f'set{i}_a'))
                if f'set{i}_b' in request.POST:
                    setattr(match, f'set{i}_b', _opt_int(f'set{i}_b'))

        match.save()
        payload = self._serialize_category_matches(tournament, cat)
        payload['saved_match_id'] = match.pk
        if match.status == 'completed':
            if match.winner_team_id:
                wname = match.winner_team.name
            elif match.winner_id:
                wname = match.winner.name
            else:
                wname = ''
            payload['saved_notice'] = f'✓ Finalizado! ({wname})' if wname else '✓ Finalizado!'
            payload['saved_notice_level'] = 'success'
        elif not tournament.is_direct_score and (
            match.sets_a is not None or match.sets_b is not None or match.set1_a is not None or match.set1_b is not None
        ):
            stw = tournament.sets_to_win
            sw = 'set' if stw == 1 else 'sets'
            payload['saved_notice'] = f'⚠ Parcial salvo: precisa de {stw} {sw} para encerrar'
            payload['saved_notice_level'] = 'warning'
        else:
            payload['saved_notice'] = '✓ Salvo!'
            payload['saved_notice_level'] = 'success'
        payload['tournament_matches_count'] = Match.objects.filter(
            tournament=tournament, is_bye=False
        ).exclude(status='cancelled').count()
        return JsonResponse(payload)

    def _view_cat_remove_participant(self, request, object_id, cat_id, cp_id):
        from django.http import JsonResponse
        if request.method != 'POST':
            return JsonResponse({'ok': False, 'error': 'Método inválido.'}, status=405)
        tournament = self.get_queryset(request).filter(pk=object_id).first()
        if not tournament or not self.has_change_permission(request, tournament):
            return JsonResponse({'ok': False, 'error': 'Sem permissão.'}, status=403)
        cat = Category.objects.filter(pk=cat_id, tournament=tournament).first()
        if not cat:
            return JsonResponse({'ok': False, 'error': 'Categoria não encontrada.'}, status=404)
        deleted, _ = CategoryPlayer.objects.filter(pk=cp_id, category=cat).delete()
        if not deleted:
            return JsonResponse({'ok': False, 'error': 'Inscrição não encontrada.'}, status=404)
        cat_count = cat.players.count()
        t_count = CategoryPlayer.objects.filter(category__tournament=tournament, payment_status='approved').count()
        return JsonResponse({'ok': True, 'cat_count': cat_count, 'tournament_count': t_count})

    def _get_scoped_tournament_or_redirect(self, request, object_id):
        from django.shortcuts import redirect
        from django.urls import reverse
        info = self.opts.app_label, self.opts.model_name
        change_url = reverse('admin:%s_%s_change' % info, args=[object_id])
        if request.method != 'POST':
            return None, redirect(change_url)
        obj = self.get_queryset(request).filter(pk=object_id).first()
        if not obj or not self.has_change_permission(request, obj):
            messages.error(request, 'Você não tem permissão para executar esta ação neste torneio.')
            return None, redirect(reverse('admin:%s_%s_changelist' % info))
        return obj, redirect(change_url)

    def _run_draw_for_tournament(self, request, tournament):
        from .services import generate_category_draw
        cats = list(tournament.categories.all())
        if not cats:
            messages.warning(request, 'Cadastre pelo menos uma categoria com inscritos antes de gerar.')
            return False
        any_ok = False
        for cat in cats:
            ok, msg = generate_category_draw(cat, reset_existing=True, skip_if_started=True)
            if ok:
                any_ok = True
                messages.success(request, msg)
            else:
                messages.warning(request, msg)
        return any_ok

    def _view_gerar_chaves(self, request, object_id):
        obj, resp = self._get_scoped_tournament_or_redirect(request, object_id)
        if obj is not None:
            self._run_draw_for_tournament(request, obj)
        return resp

    def _view_gerar_programacao(self, request, object_id):
        from .scheduling import generate_knockout_schedule
        obj, resp = self._get_scoped_tournament_or_redirect(request, object_id)
        if obj is not None:
            ok, msg = generate_knockout_schedule(obj.pk, reset_pending=True)
            if ok:
                messages.success(request, f'Programação gerada — {msg}')
            else:
                messages.warning(request, msg)
        return resp

    def _view_gerar_chaves_e_programacao(self, request, object_id):
        from .scheduling import generate_knockout_schedule
        obj, resp = self._get_scoped_tournament_or_redirect(request, object_id)
        if obj is not None:
            any_ok = self._run_draw_for_tournament(request, obj)
            if any_ok or Match.objects.filter(tournament=obj, status='pending').exists():
                ok_s, msg_s = generate_knockout_schedule(obj.pk, reset_pending=True)
                if ok_s:
                    messages.success(request, f'Programação gerada — {msg_s}')
                else:
                    messages.warning(request, msg_s)
        return resp

    def _view_gerar_rodadas(self, request, object_id):
        obj, resp = self._get_scoped_tournament_or_redirect(request, object_id)
        if obj is not None:
            self._run_draw_for_tournament(request, obj)
        return resp

    def _view_gerar_segunda_fase(self, request, object_id):
        from .services import generate_second_phase_knockout
        obj, resp = self._get_scoped_tournament_or_redirect(request, object_id)
        if obj is not None:
            if not obj.is_two_phase:
                messages.warning(request, f"{obj.name}: não está configurado como 'Duas Fases'.")
            else:
                cats = list(obj.categories.all())
                if not cats:
                    messages.warning(request, 'Nenhuma categoria cadastrada neste torneio.')
                for cat in cats:
                    ok, msg = generate_second_phase_knockout(cat, reset_existing=True, require_group_complete=True)
                    if ok:
                        messages.success(request, msg)
                    else:
                        messages.warning(request, msg)
        return resp

    def change_view(self, request, object_id, form_url='', extra_context=None):
        from django.urls import reverse
        extra_context = extra_context or {}
        obj = self.get_queryset(request).filter(pk=object_id).first()
        if obj is not None:
            info = self.opts.app_label, self.opts.model_name
            extra_context['tournament_action_urls'] = {
                'gerar_chaves': reverse('admin:%s_%s_gerar_chaves' % info, args=[obj.pk]),
                'gerar_programacao': reverse('admin:%s_%s_gerar_programacao' % info, args=[obj.pk]),
                'gerar_tudo': reverse('admin:%s_%s_gerar_tudo' % info, args=[obj.pk]),
                'gerar_rodadas': reverse('admin:%s_%s_gerar_rodadas' % info, args=[obj.pk]),
                'gerar_segunda_fase': reverse('admin:%s_%s_gerar_segunda_fase' % info, args=[obj.pk]),
            }
            extra_context['tournament_quick_stats'] = {
                'categories_count': obj.categories.count(),
                'participants_count': CategoryPlayer.objects.filter(category__tournament=obj, payment_status='approved').count(),
                'matches_count': Match.objects.filter(tournament=obj, is_bye=False).exclude(status='cancelled').count(),
            }
        return super().change_view(request, object_id, form_url=form_url, extra_context=extra_context)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        was_finished = form.initial.get('is_finished', False)
        is_finished = form.cleaned_data.get('is_finished', False)
        
        if is_finished and not was_finished:
            form.instance.categories.update(is_finished=True)
        elif not is_finished and was_finished:
            form.instance.categories.update(is_finished=False)

class RankingTournamentForm(forms.ModelForm):
    excel_file = forms.FileField(
        required=False, 
        label="Upload Planilha de Sorteio Automático (Simples / Duplas / Equipes)", 
        help_text=mark_safe(
            'Planilha unificada (.xlsx) com abas <b>Individuais</b>, <b>Duplas</b> e <b>Equipes</b>: o sistema lê automaticamente as abas correspondentes às modalidades marcadas em Competição (inclusive Simples + Duplas no mesmo arquivo!).<br>'
            '• Aba <b>Individuais</b>: Nome do Atleta, Categoria, E-mail, Verificado, Cabeça de Chave, Grupo (opcional).<br>'
            '• Aba <b>Duplas</b>: Nome da Dupla, Categoria, Nome do Atleta, Capitão (Sim/Não), E-mail, Verificado, Cabeça de Chave, Grupo (opcional). Reaproveita duplas já cadastradas pelo mesmo nome ou cria nova (mesmo sem atletas)!<br>'
            '• Aba <b>Equipes</b>: Nome da Equipe, Categoria, Nome do Atleta, Capitão, Camisa, E-mail, Verificado, Cabeça de Chave, Grupo (opcional).<br>'
            '<a href="/static/planilha_torneio.xlsx" download>📥 Baixar planilha unificada de sorteio</a>'
        )
    )
    
    history_file = forms.FileField(
        required=False,
        label="Upload Planilha de Histórico (Jogos já realizados)",
        help_text=mark_safe(
            'Planilha unificada (.xlsx) com abas <b>Individuais</b> e <b>Equipes</b>.<br>'
            '• Aba <b>Individuais</b>: Atleta A, Atleta B, Sets A, Sets B, Categoria, Rodada, Status.<br>'
            '• Aba <b>Equipes</b>: Equipe A, Equipe B, Placar A, Placar B, Pênaltis A, Pênaltis B, Categoria, Rodada, Status.<br>'
            '<a href="/static/planilha_historico.xlsx" download>📥 Baixar planilha unificada de histórico</a>'
        )
    )

    num_groups = forms.IntegerField(required=False, min_value=1, max_value=16, initial=2, label="Quantidade de Grupos")
    qualifiers_per_group = forms.IntegerField(required=False, min_value=1, max_value=16, initial=2, label="Classificados Diretos por Grupo")
    wildcard_count = forms.IntegerField(
        required=False,
        min_value=0,
        max_value=16,
        initial=0,
        label="Qtd. de Melhores Colocados (Repescagem)",
        widget=forms.NumberInput(attrs={'readonly': 'readonly'}),
    )
    
    class Meta:
        model = RankingTournament
        fields = '__all__'
        widgets = {
            'registration_deadline_time': forms.TimeInput(attrs={'type': 'time'}),
        }

    def clean(self):
        cleaned = super().clean()
        season_format = cleaned.get('season_format') or 'pontos_corridos'
        use_groups = bool(cleaned.get('use_groups'))
        ko_size = int(cleaned.get('knockout_stage_size') or 8)
        ng = cleaned.get('num_groups')
        qpg = cleaned.get('qualifiers_per_group')
        include_wc = bool(cleaned.get('include_best_wildcards'))

        if season_format != 'duas_fases':
            cleaned['num_groups'] = ng or 2
            cleaned['qualifiers_per_group'] = qpg or 2
            cleaned['include_best_wildcards'] = False
            cleaned['wildcard_count'] = 0
            return cleaned

        if not use_groups:
            cleaned['num_groups'] = 1
            cleaned['qualifiers_per_group'] = ko_size
            cleaned['include_best_wildcards'] = False
            cleaned['wildcard_count'] = 0
            return cleaned

        cleaned['num_groups'] = ng or 2
        cleaned['qualifiers_per_group'] = qpg or 2

        tmp = Tournament(
            tournament_type='ranking',
            season_format=season_format,
            use_groups=use_groups,
            num_groups=cleaned['num_groups'],
            knockout_stage_size=ko_size,
            qualifiers_per_group=cleaned['qualifiers_per_group'],
            include_best_wildcards=include_wc,
        )
        res = tmp.validate_two_phase_config()
        if not res['valid']:
            raise forms.ValidationError(res['message'])
        cleaned['wildcard_count'] = res['missing'] if (include_wc and res['missing'] > 0) else 0
        if res['missing'] == 0:
            cleaned['include_best_wildcards'] = False
        return cleaned

@admin.register(RankingTournament)
class RankingTournamentAdmin(TournamentAdmin):
    form = RankingTournamentForm
    actions = ['gerar_tabela_primeira_fase', 'gerar_segunda_fase_mata_mata']

    @admin.action(description="Gerar / Regerar Rodadas / 1ª Fase (Simples / Duplas / Equipes)")
    def gerar_tabela_primeira_fase(self, request, queryset):
        from .services import generate_category_draw
        for tournament in queryset:
            cats = list(tournament.categories.all())
            if not cats:
                messages.warning(request, f"{tournament.name}: nenhuma categoria cadastrada.")
                continue
            for cat in cats:
                ok, msg = generate_category_draw(cat, reset_existing=True, skip_if_started=True)
                if ok:
                    messages.success(request, f"{tournament.name}: {msg}")
                else:
                    messages.warning(request, f"{tournament.name}: {msg}")

    @admin.action(description="Gerar / Regerar 2ª Fase (Mata-Mata) a partir da classificação da 1ª Fase")
    def gerar_segunda_fase_mata_mata(self, request, queryset):
        from .services import generate_second_phase_knockout
        for tournament in queryset:
            if not tournament.is_two_phase:
                messages.warning(request, f"{tournament.name}: não está configurado como 'Duas Fases'.")
                continue
            for cat in tournament.categories.all():
                ok, msg = generate_second_phase_knockout(cat, reset_existing=True, require_group_complete=True)
                if ok:
                    messages.success(request, f"{tournament.name}: {msg}")
                else:
                    messages.warning(request, f"{tournament.name}: {msg}")

    fieldsets = (
        ('Informações do Ranking', {
            'fields': ('club', 'department', 'name', 'competition_type', 'scoring_system', 'set_format',
                       ('team_min_players', 'team_max_players'),
                       'current_round', 'start_date', 'end_date', ('registration_deadline', 'registration_deadline_time'), 'use_site_registration', 'number_of_brackets',
                       'allow_player_scheduling', 'allow_player_results', 'match_duration',
                       'is_active', 'is_finished')
        }),
        ('Modelo de Disputa (Sazonal — 1ª Fase + 2ª Fase Mata-Mata)', {
            'description': (
                'Escolha "Duas Fases" para realizar fase classificatória (grupos ou grupo único, 1 ou 2 turnos) '
                'seguida de mata-mata final com os melhores classificados. O sistema valida automaticamente todas as combinações de grupos e repescagem.'
            ),
            'fields': (
                'season_format',
                ('use_groups', 'num_groups'),
                ('group_stage_turns', 'knockout_stage_size'),
                ('qualifiers_per_group', 'include_best_wildcards', 'wildcard_count'),
                ('knockout_legs', 'knockout_final_single_leg'),
            ),
        }),
        ('Detalhes (Aba Informações)', {
            'fields': ('information', 'location_name', 'location_address', 'location_url',
                       'contact_whatsapp', 'whatsapp_group_link', 'message_for_athletes', 'fee_observation')
        }),
        ('Upload de Atletas / Equipes (Gera as rodadas Automaticamente)', {
            'fields': ('excel_file', 'history_file'),
        }),
        ('Escolha o Modelo de Pontuação', {
            'description': (
                'Deixe EM BRANCO os campos abaixo para não usar sistema de pontuação personalizado.'
            ),
            'classes': ('collapse',),
            'fields': (
                ('points_team_win', 'points_team_loss', 'points_team_draw'),
                'use_points_by_set',
                ('points_winner_2x0', 'points_winner_2x1'),
                ('points_loser_2x1', 'points_loser_2x0'),
                'use_points_by_round',
                ('pts_round64_participant', 'pts_round64_winner'),
                ('pts_round32_participant', 'pts_round32_winner'),
                ('pts_round16_participant', 'pts_round16_winner'),
                ('pts_oitavas_participant', 'pts_oitavas_winner'),
                ('pts_quartas_participant', 'pts_quartas_winner'),
                ('pts_semi_participant',    'pts_semi_winner'),
                ('pts_final_participant',   'pts_final_winner'),
                'pts_campeon',
            ),
        }),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).filter(tournament_type='ranking')
        
    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        
        # 1. PROCESSAR SORTEIO AUTOMÁTICO
        excel_file = form.cleaned_data.get('excel_file')
        if excel_file:
            self._process_draw_upload(request, obj, excel_file)
            
        # 2. PROCESSAR HISTÓRICO DE JOGOS
        history_file = form.cleaned_data.get('history_file')
        if history_file:
            self._process_history_upload(request, obj, history_file)

    def _process_draw_upload(self, request, obj, excel_file):
        try:
            from .services import import_teams_from_workbook, import_doubles_from_workbook, pick_workbook_sheet
            if obj.is_team_based:
                ok, summary, warns = import_teams_from_workbook(request, obj, excel_file, mode="ranking")
                for w in warns:
                    messages.warning(request, w)
                if ok:
                    messages.success(request, summary)
                else:
                    messages.error(request, summary)
                return ok

            wb = openpyxl.load_workbook(excel_file)
            doubles_ok = False
            if obj.has_duplas:
                ok_d, summary_d, warns_d = import_doubles_from_workbook(request, obj, excel_file, mode="ranking", workbook=wb)
                for w in warns_d:
                    messages.warning(request, w)
                if ok_d:
                    messages.success(request, summary_d)
                    doubles_ok = True
                elif not obj.has_simples:
                    messages.error(request, summary_d)
                    return False

            if not obj.has_simples and obj.has_duplas:
                return doubles_ok

            sheet = pick_workbook_sheet(wb, modality="simples")
            
            categories_affected = set()
            headers = {}
            entries = []
            
            for i, row in enumerate(sheet.iter_rows(values_only=True)):
                if not row:
                    continue
                    
                # Header processing
                if not headers:
                    temp_headers = {}
                    for col_idx, val in enumerate(row):
                        if val is not None:
                            val = str(val).strip().lower()
                            if val in ['nome', 'atleta', 'nome do atleta', 'jogador']:
                                temp_headers['nome'] = col_idx
                            elif val in ['categoria', 'cat']:
                                temp_headers['categoria'] = col_idx
                            elif val in ['e mail', 'email', 'e-mail']:
                                temp_headers['email'] = col_idx
                            elif 'verificado' in val or val == 'verified':
                                temp_headers['verificado'] = col_idx
                            elif 'cabe' in val or val == 'seed':
                                temp_headers['seed'] = col_idx
                            elif val in ['grupo', 'group', 'chave']:
                                temp_headers['grupo'] = col_idx
                    
                    if 'nome' in temp_headers:
                        headers = temp_headers
                    continue

                # Data processing
                name_idx = headers.get('nome')
                cat_idx = headers.get('categoria')
                email_idx = headers.get('email')
                verificado_idx = headers.get('verificado')
                seed_idx = headers.get('seed')
                grupo_idx = headers.get('grupo')
                
                player_name = str(row[name_idx]).strip() if name_idx is not None and len(row) > name_idx and row[name_idx] is not None else ''
                
                if not player_name or player_name.lower() == 'nan':
                    continue
                    
                category_name = None
                if cat_idx is not None and len(row) > cat_idx and row[cat_idx] is not None:
                    category_name = str(row[cat_idx]).strip()
                    if category_name.lower() == 'nan' or not category_name:
                        category_name = None

                pemail = None
                if email_idx is not None and len(row) > email_idx and row[email_idx] is not None:
                    val = str(row[email_idx]).strip()
                    if val and val.lower() != 'nan':
                        pemail = val

                pverificado = False
                if verificado_idx is not None and len(row) > verificado_idx and row[verificado_idx] is not None:
                    val = str(row[verificado_idx]).strip().lower()
                    if val in ['sim', 's', 'yes', 'y', '1', 'true', 'verdadeiro', 'x']:
                        pverificado = True

                is_seed = False
                if seed_idx is not None and len(row) > seed_idx and row[seed_idx] is not None:
                    val = str(row[seed_idx]).strip().lower()
                    if val in ['sim', 's', 'yes', 'y', '1', 'true', 'verdadeiro', 'x']:
                        is_seed = True

                from .services import _normalize_group_label
                group_label = None
                if grupo_idx is not None and len(row) > grupo_idx and row[grupo_idx] is not None:
                    group_label = _normalize_group_label(row[grupo_idx])

                if not category_name:
                    category_name = "Sem Categoria"

                entries.append((player_name, category_name, pemail, pverificado, is_seed, group_label))

            if not headers:
                if doubles_ok:
                    return True
                messages.error(request, "A coluna 'Nome' ou 'Atleta' não foi encontrada em nenhuma linha da planilha.")
                return False

            if not entries:
                if doubles_ok:
                    return True
                messages.warning(request, 'Nenhum atleta encontrado na planilha.')
                return False
                
            for pname, cname, pemail, pverificado, is_seed, group_label in entries:
                category, _ = Category.objects.get_or_create(tournament=obj, modality='simples', name=cname)
                categories_affected.add(category)
                
                player = None
                user = None
                
                if pemail:
                    # Search for user by email
                    from django.contrib.auth.models import User
                    user = User.objects.filter(email=pemail).first() or User.objects.filter(username=pemail).first()
                    
                    if user:
                        # Mantém o nome do atleta que já existe, caso ele já tenha perfil
                        existing_any_player = Player.objects.filter(user=user).first()
                        if existing_any_player:
                            pname = existing_any_player.name
                            
                        # Só aproveita o player se for do MESMO CLUBE
                        player = Player.objects.filter(user=user, club=obj.club).first()
                            
                if not player:
                    # If we didn't find an existing player by email/user, create/get by name
                    player, _ = Player.objects.get_or_create(club=obj.club, name=pname)
                    
                # Se já tínhamos um usuário existente, vincula este novo player a ele
                if user and not player.user:
                    player.user = user
                    player.save()
                
                if pemail and not player.user:
                    if not user:
                        # Criar novo usuário
                        from django.utils.crypto import get_random_string
                        from allauth.account.models import EmailAddress
                        from django.core.mail import send_mail
                        from django.conf import settings
                        
                        from core.utils import generate_friendly_username
                        friendly_username = generate_friendly_username(pname, pemail)
                        initial_password = get_random_string(8)
                        user = User.objects.create_user(username=friendly_username, email=pemail, password=initial_password)
                        user.first_name = pname.split()[0]
                        user.save()
                        
                        # Definir o e-mail no allauth e verificar
                        email_address = EmailAddress.objects.create(
                            user=user,
                            email=pemail,
                            verified=pverificado,
                            primary=True
                        )
                        
                        # Enviar email
                        subject = f"Bem-vindo(a) ao {obj.club.name}"
                        message = (
                            f"Olá {pname},\n\n"
                            f"Seu cadastro no {obj.name} do {obj.club.name} foi criado.\n\n"
                            f"Entre com seu usuário {friendly_username} ou seu email {pemail}.\n"
                            f"Sua senha inicial de acesso é: {initial_password}\n\n"
                            f"Sugerimos que ao acessar o Painel de Atleta na aba Meu Perfil faça a redefinição de sua senha.\n\n"
                            f"Obrigado e um ótimo torneio!\n\n"
                        )
                        if pverificado:
                            message += "Sua conta já está ativada e pronta para uso."
                        else:
                            message += "Você receberá em instantes um e-mail com um link para confirmar e ativar sua conta."
                            
                        try:
                            send_mail(
                                subject,
                                message,
                                settings.DEFAULT_FROM_EMAIL,
                                [pemail],
                                fail_silently=True,
                            )
                        except Exception:
                            pass
                            
                        # Se nao verificado, enviar email confirmacao do Allauth
                        if not pverificado:
                            try:
                                email_address.send_confirmation(request)
                            except Exception:
                                pass
                                
                    # Vincula o usuario existente ou o recem criado
                    player.user = user
                    player.save()
                    
                if user:
                    from core.models import PlayerLinkRequest
                    existing_reqs = PlayerLinkRequest.objects.filter(
                        user=user,
                        club=obj.club,
                        player=player,
                    )
                    if not existing_reqs.exists():
                        PlayerLinkRequest.objects.create(
                            user=user,
                            club=obj.club,
                            player=player,
                            status='approved'
                        )
                    elif not existing_reqs.filter(status='approved').exists():
                        req = existing_reqs.first()
                        req.status = 'approved'
                        req.save()
                    
                cp, created_cp = CategoryPlayer.objects.get_or_create(
                    category=category,
                    player=player,
                    defaults={'is_seed': is_seed, 'group_name': group_label},
                )
                if not created_cp:
                    changed_fields = []
                    if is_seed and not cp.is_seed:
                        cp.is_seed = True
                        changed_fields.append('is_seed')
                    if group_label and cp.group_name != group_label:
                        cp.group_name = group_label
                        changed_fields.append('group_name')
                    if changed_fields:
                        cp.save(update_fields=changed_fields)
                
            if obj.is_two_phase:
                from .services import generate_two_phase_group_stage
                for category in categories_affected:
                    if Match.objects.filter(category=category, status='completed').exists():
                        messages.warning(request, f"Categoria '{category.name}' ignorada para sorteio: já possui jogos finalizados.")
                        continue
                    ok_tp, msg_tp = generate_two_phase_group_stage(category, reset_existing=True)
                    if ok_tp:
                        messages.success(request, msg_tp)
                    else:
                        messages.warning(request, msg_tp)
                return True

            matches_created = 0
            
            for category in categories_affected:
                if Match.objects.filter(category=category, status='completed').exists():
                    messages.warning(request, f"Categoria '{category.name}' ignorada para sorteio: já possui jogos finalizados.")
                    continue
                
                Match.objects.filter(category=category, status='pending').delete()
                
                players = list(Player.objects.filter(categoryplayer__category=category))
                if len(players) < 2:
                    continue
                    
                if len(players) % 2 != 0:
                    players.append(None) # None representará o "Bye/Folga"
                    
                n = len(players)
                rounds = n - 1
                
                for r in range(rounds):
                    for i in range(n // 2):
                        p1 = players[i]
                        p2 = players[n - 1 - i]
                        
                        if p1 is not None and p2 is not None:
                            Match.objects.create(
                                category=category,
                                tournament=obj,
                                round_number=r + 1,
                                player_a=p1,
                                player_b=p2,
                                status='pending'
                            )
                            matches_created += 1
                    
                    players = [players[0]] + [players[-1]] + players[1:-1]
                    
            messages.success(request, f"Sorteio realizado: {matches_created} partidas pendentes geradas.")
            
        except Exception as e:
            messages.error(request, f"Erro ao processar planilha de sorteio: {str(e)}")

    def _process_history_upload(self, request, obj, history_file):
        try:
            from .services import import_team_history_from_workbook, pick_workbook_sheet
            if obj.is_team_based:
                ok, summary, warns = import_team_history_from_workbook(request, obj, history_file)
                for w in warns:
                    messages.warning(request, w)
                if ok:
                    messages.success(request, summary)
                else:
                    messages.error(request, summary)
                return ok

            wb = openpyxl.load_workbook(history_file)
            sheet = pick_workbook_sheet(wb, is_team_based=False)
            
            matches_imported = 0
            
            for i, row in enumerate(sheet.iter_rows(values_only=True)):
                if not row or len(row) < 6:
                    continue
                    
                player_a_name = str(row[0]).strip() if row[0] else ""
                player_b_name = str(row[1]).strip() if row[1] else ""
                
                if not player_a_name or not player_b_name:
                    continue
                    
                if i == 0 and player_a_name.lower() in ['atleta a', 'jogador a']:
                    continue
                
                try:
                    sets_a = int(row[2]) if row[2] is not None else 0
                    sets_b = int(row[3]) if row[3] is not None else 0
                    category_name = str(row[4]).strip() if row[4] else "Única"
                    round_number = int(row[5]) if row[5] is not None else 1
                    status_raw = str(row[6]).strip().lower() if len(row) > 6 and row[6] is not None else "finalizado"
                except ValueError:
                    continue
                    
                match_status = 'pending' if status_raw in ['pendente', 'pending', 'aguardando'] else 'completed'
                
                category, _ = Category.objects.get_or_create(tournament=obj, name=category_name)
                
                pa, _ = Player.objects.get_or_create(club=obj.club, name=player_a_name)
                pb, _ = Player.objects.get_or_create(club=obj.club, name=player_b_name)
                
                cpa, _ = CategoryPlayer.objects.get_or_create(category=category, player=pa)
                cpb, _ = CategoryPlayer.objects.get_or_create(category=category, player=pb)
                
                winner = None
                if match_status == 'completed':
                    if sets_a > sets_b:
                        winner = pa
                    elif sets_b > sets_a:
                        winner = pb
                    
                Match.objects.create(
                    category=category,
                    tournament=obj,
                    round_number=round_number,
                    player_a=pa,
                    player_b=pb,
                    sets_a=sets_a if match_status == 'completed' else None,
                    sets_b=sets_b if match_status == 'completed' else None,
                    winner=winner,
                    status=match_status
                )
                
                matches_imported += 1
                # Atualiza pontos apenas se o jogo foi finalizado
                # (Removido cálculo manual aqui, agora os Signals disparam o Category.recalculate_points() automaticamente)
                
            messages.success(request, f"Histórico importado: {matches_imported} partidas processadas com sucesso. A classificação foi atualizada.")
            
        except Exception as e:
            messages.error(request, f"Erro ao processar planilha de histórico: {str(e)}")

@admin.register(KnockoutTournament)
class KnockoutTournamentAdmin(TournamentAdmin):
    def get_changeform_initial_data(self, request):
        initial = super().get_changeform_initial_data(request)
        initial['allow_player_scheduling'] = False
        initial['allow_player_results'] = False
        return initial

    def get_queryset(self, request):
        return super().get_queryset(request).filter(tournament_type='knockout')

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        was_finished = form.initial.get('is_finished', False)
        is_finished = form.cleaned_data.get('is_finished', False)
        
        if is_finished and not was_finished:
            form.instance.categories.update(is_finished=True)
        elif not is_finished and was_finished:
            form.instance.categories.update(is_finished=False)

    # ── Formulário com upload e pontuação ──────────────────────────────────────
    class KnockoutForm(forms.ModelForm):
        excel_file = forms.FileField(
            required=False,
            label="Upload Planilha de Atletas / Duplas / Equipes",
            help_text=mark_safe(
                'Planilha unificada (.xlsx) com abas <b>Individuais</b>, <b>Duplas</b> e <b>Equipes</b>: o sistema lê automaticamente as abas das modalidades selecionadas em Competição (inclusive Simples + Duplas no mesmo arquivo!).<br>'
                '• Aba <b>Individuais</b>: Nome do Atleta, Categoria, E-mail, Verificado, Cabeça de Chave ("x").<br>'
                '• Aba <b>Duplas</b>: Nome da Dupla, Categoria, Nome do Atleta, Capitão, E-mail, Verificado, Cabeça de Chave ("x"). Reaproveita duplas já cadastradas pelo mesmo nome!<br>'
                '• Aba <b>Equipes</b>: Nome da Equipe, Categoria, Nome do Atleta, Capitão, Camisa, E-mail, Verificado, Cabeça de Chave ("x").'
                '<br><a href="/clubes/download/modelo-torneio/" download>📥 Baixar planilha modelo unificada</a>'
            )
        )
        # Pontuação por resultado — todos opcionais no torneio eliminatório
        points_winner_2x0 = forms.IntegerField(required=False, label="Pontos (Vitória 2x0)", initial=None)
        points_winner_2x1 = forms.IntegerField(required=False, label="Pontos (Vitória 2x1)", initial=None)
        points_loser_2x1  = forms.IntegerField(required=False, label="Pontos (Derrota 2x1)", initial=None)
        points_loser_2x0  = forms.IntegerField(required=False, label="Pontos (Derrota 2x0)", initial=None)
        regenerate_schedule = forms.BooleanField(
            required=False,
            label="Refazer programação dos jogos pendentes ao salvar",
            help_text=(
                "Use esta opção caso tenha alterado a previsão de tempo das partidas, as quadras disponíveis, "
                "o expediente do clube ou as datas do torneio. Reagenda apenas os jogos ainda pendentes — "
                "NÃO afeta o chaveamento existente, atletas inscritos nem jogos já finalizados."
            ),
        )

        class Meta:
            model = KnockoutTournament
            fields = '__all__'
            widgets = {
                'registration_deadline_time': forms.TimeInput(attrs={'type': 'time'}),
            }

        def save(self, commit=True):
            instance = super().save(commit=False)
            # Se os campos de pontuação por resultado forem None, salva None
            # (o model tem default, mas aqui queremos permitir branco = sem pontuação)
            for field in ('points_winner_2x0', 'points_winner_2x1', 'points_loser_2x1', 'points_loser_2x0'):
                val = self.cleaned_data.get(field)
                setattr(instance, field, val)  # None se deixado em branco
            if commit:
                instance.save()
            return instance

    form = KnockoutForm
    actions = ['gerar_chave_equipes', 'refazer_programacao']

    @admin.action(description="Gerar chaveamento para inscritos (Simples / Duplas / Equipes)")
    def gerar_chave_equipes(self, request, queryset):
        from .services import generate_category_draw
        for tournament in queryset:
            cats = list(tournament.categories.all())
            if not cats:
                messages.warning(request, f"{tournament.name}: nenhuma categoria cadastrada.")
                continue
            for cat in cats:
                ok, msg = generate_category_draw(cat, reset_existing=True, skip_if_started=True)
                if ok:
                    messages.success(request, f"{tournament.name}: {msg}")
                else:
                    messages.warning(request, f"{tournament.name}: {msg}")

    @admin.action(description="Refazer programação automática dos jogos pendentes (não afeta o chaveamento)")
    def refazer_programacao(self, request, queryset):
        from .scheduling import generate_knockout_schedule
        for tournament in queryset:
            success, msg = generate_knockout_schedule(tournament.id, reset_pending=True)
            if success:
                messages.success(request, f"{tournament.name}: Programação refeita — {msg}")
            else:
                messages.warning(request, f"{tournament.name}: {msg}")

    fieldsets = (
        ('Informações do Torneio', {
            'fields': ('club', 'department', 'name', 'competition_type', 'scoring_system', 'set_format',
                       ('team_min_players', 'team_max_players'),
                       'start_date', 'end_date', ('registration_deadline', 'registration_deadline_time'), 'use_site_registration', 'number_of_brackets',
                       'allow_player_scheduling', 'allow_player_results', 'match_duration', 'regenerate_schedule',
                       'hide_brackets', 'hide_schedule',
                       'is_active', 'is_finished')
        }),
        ('Detalhes (Aba Informações)', {
            'fields': ('information', 'location_name', 'location_address', 'location_url',
                       'contact_whatsapp', 'whatsapp_group_link', 'message_for_athletes', 'fee_observation')
        }),
        ('Upload de Atletas / Equipes (Gera as Chaves Automaticamente)', {
            'fields': ('excel_file',),
        }),
        ('Escolha o Modelo de Pontuação', {
            'description': (
                'Deixe EM BRANCO os campos abaixo para não usar sistema de pontuação '
                '(somente campeão e vice serão definidos).'
            ),
            'classes': ('collapse',),
            'fields': (
                ('points_team_win', 'points_team_loss', 'points_team_draw'),
                'use_points_by_set',
                ('points_winner_2x0', 'points_winner_2x1'),
                ('points_loser_2x1', 'points_loser_2x0'),
                'use_points_by_round',
                ('pts_round64_participant', 'pts_round64_winner'),
                ('pts_round32_participant', 'pts_round32_winner'),
                ('pts_round16_participant', 'pts_round16_winner'),
                ('pts_oitavas_participant', 'pts_oitavas_winner'),
                ('pts_quartas_participant', 'pts_quartas_winner'),
                ('pts_semi_participant',    'pts_semi_winner'),
                ('pts_final_participant',   'pts_final_winner'),
                'pts_campeon',
            ),
        }),
    )

    def save_model(self, request, obj, form, change):
        from django.db import transaction
        from django.db.models.signals import post_save
        from .models import Match, update_category_points

        obj.tournament_type = 'knockout'
        super().save_model(request, obj, form, change)
        excel_file = form.cleaned_data.get('excel_file')
        if excel_file:
            post_save.disconnect(update_category_points, sender=Match)
            try:
                try:
                    with transaction.atomic():
                        bracket_ok = self._generate_knockout_bracket(request, obj, excel_file)
                except Exception as e:
                    bracket_ok = False
                    messages.error(request, f'Erro ao processar planilha: {str(e)}')

                if bracket_ok:
                    with transaction.atomic():
                        from .scheduling import generate_knockout_schedule
                        success, msg = generate_knockout_schedule(obj.id)
                        if success:
                            messages.success(request, f"Programação gerada automaticamente: {msg}")
                        else:
                            messages.warning(request, f"Atenção ao gerar programação: {msg}")

                    # Atualizar pontos depois de salvar tudo
                    for cat in obj.categories.all():
                        cat.recalculate_points()
            finally:
                post_save.connect(update_category_points, sender=Match)
        elif form.cleaned_data.get('regenerate_schedule'):
            from .scheduling import generate_knockout_schedule
            success, msg = generate_knockout_schedule(obj.id, reset_pending=True)
            if success:
                messages.success(request, f"Programação refeita automaticamente: {msg}")
            else:
                messages.warning(request, f"Atenção ao refazer programação: {msg}")

    # ── Geração do bracket ──────────────────────────────────────────────────────
    def _generate_knockout_bracket(self, request, obj, excel_file):
        import math, random
        from collections import defaultdict
        from django.contrib.auth.models import User
        from django.utils.crypto import get_random_string
        from allauth.account.models import EmailAddress
        from django.core.mail import send_mail
        from django.conf import settings

        try:
            from .services import import_teams_from_workbook, import_doubles_from_workbook, pick_workbook_sheet
            if obj.is_team_based:
                ok, summary, warns = import_teams_from_workbook(request, obj, excel_file, mode="knockout")
                for w in warns:
                    messages.warning(request, w)
                if ok:
                    messages.success(request, summary)
                else:
                    messages.error(request, summary)
                return ok

            wb = openpyxl.load_workbook(excel_file)
            doubles_ok = False
            if obj.has_duplas:
                ok_d, summary_d, warns_d = import_doubles_from_workbook(request, obj, excel_file, mode="knockout", workbook=wb)
                for w in warns_d:
                    messages.warning(request, w)
                if ok_d:
                    messages.success(request, summary_d)
                    doubles_ok = True
                elif not obj.has_simples:
                    messages.error(request, summary_d)
                    return False

            if not obj.has_simples and obj.has_duplas:
                return doubles_ok

            sheet = pick_workbook_sheet(wb, modality="simples")

            entries = []
            headers = {}
            
            for i, row in enumerate(sheet.iter_rows(values_only=True)):
                if not row or not any(row):
                    continue
                
                # Assume first valid row is headers
                if not headers:
                    temp_headers = {}
                    for col_idx, cell_value in enumerate(row):
                        if cell_value:
                            val = str(cell_value).strip().lower()
                            # Normaliza nomes comuns
                            if val in ['nome', 'atleta', 'nome do atleta', 'jogador']:
                                temp_headers['nome'] = col_idx
                            elif val in ['categoria', 'cat']:
                                temp_headers['categoria'] = col_idx
                            elif val in ['cabeça de chave', 'cabeca de chave', 'seed']:
                                temp_headers['cabeça de chave'] = col_idx
                            elif val in ['e mail', 'email', 'e-mail']:
                                temp_headers['email'] = col_idx
                            elif 'verificado' in val or val == 'verified':
                                temp_headers['verificado'] = col_idx
                    
                    if 'nome' in temp_headers:
                        headers = temp_headers
                    continue

                # Data rows
                name_idx = headers.get('nome')
                cat_idx = headers.get('categoria')
                seed_idx = headers.get('cabeça de chave')
                email_idx = headers.get('email')
                verificado_idx = headers.get('verificado')
                
                pname = str(row[name_idx]).strip() if name_idx is not None and len(row) > name_idx and row[name_idx] is not None else ''
                
                if not pname or pname.lower() == 'nan':
                    continue
                    
                cname = None
                if cat_idx is not None and len(row) > cat_idx and row[cat_idx] is not None:
                    cname = str(row[cat_idx]).strip()
                    if cname.lower() == 'nan' or not cname:
                        cname = None
                        
                is_seed = False
                if seed_idx is not None and len(row) > seed_idx and row[seed_idx] is not None:
                    s_val = str(row[seed_idx]).strip().lower()
                    if s_val in ('x', 'sim', 's', 'yes', '1', 'true'):
                        is_seed = True

                pemail = None
                if email_idx is not None and len(row) > email_idx and row[email_idx] is not None:
                    val = str(row[email_idx]).strip()
                    if val and val.lower() != 'nan':
                        pemail = val

                pverificado = False
                if verificado_idx is not None and len(row) > verificado_idx and row[verificado_idx] is not None:
                    val = str(row[verificado_idx]).strip().lower()
                    if val in ['sim', 's', 'yes', 'y', '1', 'true', 'verdadeiro', 'x']:
                        pverificado = True

                if not cname:
                    cname = "Sem Categoria"

                entries.append((pname, cname, is_seed, pemail, pverificado))

            if not headers:
                if doubles_ok:
                    return True
                messages.error(request, "A coluna 'Nome' ou 'Atleta' não foi encontrada em nenhuma linha da planilha.")
                return False

            if not entries:
                if doubles_ok:
                    return True
                messages.warning(request, 'Nenhum atleta encontrado na planilha.')
                return False

            categories_data = defaultdict(lambda: {'players': [], 'seeds': []})
            for pname, cname, is_seed, pemail, pverificado in entries:
                player = None
                user = None
                
                if pemail:
                    # Search for user by email
                    user = User.objects.filter(email=pemail).first() or User.objects.filter(username=pemail).first()
                    
                    if user:
                        # Mantém o nome do atleta que já existe, caso ele já tenha perfil
                        existing_any_player = Player.objects.filter(user=user).first()
                        if existing_any_player:
                            pname = existing_any_player.name
                            
                        # Só aproveita o player se for do MESMO CLUBE
                        player = Player.objects.filter(user=user, club=obj.club).first()
                            
                if not player:
                    # If we didn't find an existing player by email/user, create/get by name
                    player, _ = Player.objects.get_or_create(club=obj.club, name=pname)
                    
                # Se já tínhamos um usuário existente, vincula este novo player a ele
                if user and not player.user:
                    player.user = user
                    player.save()
                
                if pemail and not player.user:
                    if not user:
                        # Criar novo usuário
                        from core.utils import generate_friendly_username
                        friendly_username = generate_friendly_username(pname, pemail)
                        initial_password = get_random_string(8)
                        user = User.objects.create_user(username=friendly_username, email=pemail, password=initial_password)
                        user.first_name = pname.split()[0]
                        user.save()
                        
                        # Definir o e-mail no allauth e verificar
                        email_address = EmailAddress.objects.create(
                            user=user,
                            email=pemail,
                            verified=pverificado,
                            primary=True
                        )
                        
                        # Enviar email
                        subject = f"Bem-vindo(a) ao {obj.club.name}"
                        message = (
                            f"Olá {pname},\n\n"
                            f"Seu cadastro no {obj.name} do {obj.club.name} foi criado.\n\n"
                            f"Entre com seu usuário {friendly_username} ou seu email {pemail}.\n"
                            f"Sua senha inicial de acesso é: {initial_password}\n\n"
                            f"Sugerimos que ao acessar o Painel de Atleta na aba Meu Perfil faça a redefinição de sua senha.\n\n"
                            f"Obrigado e um ótimo torneio!\n\n"
                        )
                        if pverificado:
                            message += "Sua conta já está ativada e pronta para uso."
                        else:
                            message += "Você receberá em instantes um e-mail com um link para confirmar e ativar sua conta."
                            
                        try:
                            send_mail(
                                subject,
                                message,
                                settings.DEFAULT_FROM_EMAIL,
                                [pemail],
                                fail_silently=True,
                            )
                        except Exception:
                            pass
                            
                        # Se nao verificado, enviar email confirmacao do Allauth
                        if not pverificado:
                            try:
                                email_address.send_confirmation(request)
                            except Exception:
                                pass
                                
                    # Vincula o usuario existente ou o recem criado
                    player.user = user
                    player.save()
                    
                if user:
                    from core.models import PlayerLinkRequest
                    existing_reqs = PlayerLinkRequest.objects.filter(
                        user=user,
                        club=obj.club,
                        player=player,
                    )
                    if not existing_reqs.exists():
                        PlayerLinkRequest.objects.create(
                            user=user,
                            club=obj.club,
                            player=player,
                            status='approved'
                        )
                    elif not existing_reqs.filter(status='approved').exists():
                        req = existing_reqs.first()
                        req.status = 'approved'
                        req.save()
                    
                categories_data[cname]['players'].append(player)
                if is_seed:
                    categories_data[cname]['seeds'].append(player)

            total_cats = 0
            for cat_name, cat_data in categories_data.items():
                players = cat_data['players']
                seeds   = cat_data['seeds']
                if len(players) < 2:
                    messages.warning(request, f"Categoria '{cat_name}' ignorada: menos de 2 atletas.")
                    continue

                category, _ = Category.objects.get_or_create(tournament=obj, modality='simples', name=cat_name)

                for idx, player in enumerate(players):
                    is_s = player in seeds
                    sn   = seeds.index(player) + 1 if is_s else None
                    cp, created = CategoryPlayer.objects.get_or_create(
                        category=category, player=player,
                        defaults={'is_seed': is_s, 'seed_number': sn}
                    )
                    if not created:
                        cp.is_seed     = is_s
                        cp.seed_number = sn
                        cp.save()

                Match.objects.filter(category=category, tournament=obj).delete()
                self._build_bracket(category, players, seeds)
                total_cats += 1

            messages.success(request, f'Bracket criado com sucesso para {total_cats} categoria(s).')
            return True

        except Exception:
            raise

    def _build_bracket(self, category, players, seeds):
        import math, random

        num_players = len(players)
        bracket_size = 2 ** math.ceil(math.log2(max(2, num_players)))
        
        seeded_players = seeds
        unseeded_players = [p for p in players if p not in seeds]
        
        random.shuffle(unseeded_players)
        
        padded_players = seeded_players + unseeded_players
        while len(padded_players) < bracket_size:
            padded_players.append(None)
            
        def get_seed_order(n):
            if n == 1:
                return [1]
            half = get_seed_order(n // 2)
            res = []
            for s in half:
                res.append(s)
                res.append(n - s + 1)
            return res
            
        seed_pattern = get_seed_order(bracket_size)
        
        slots = [None] * bracket_size
        for i, rank in enumerate(seed_pattern):
            slots[i] = padded_players[rank - 1]
            
        def get_phase_name(round_num, total_rounds):
            rounds_left = total_rounds - round_num
            if rounds_left == 0: return "Final"
            if rounds_left == 1: return "Semifinal"
            if rounds_left == 2: return "Quartas de Final"
            if rounds_left == 3: return "Oitavas de Final"
            return f"{round_num}ª Rodada"
            
        def build_tree(round_num, max_rounds, match_pos, next_m):
            m = Match.objects.create(
                tournament=category.tournament,
                category=category,
                round_number=round_num,
                phase=get_phase_name(round_num, max_rounds),
                next_match=next_m,
                position_in_bracket=match_pos,
                status='pending'
            )
            if round_num > 1:
                build_tree(round_num - 1, max_rounds, match_pos * 2 - 1, m)
                build_tree(round_num - 1, max_rounds, match_pos * 2, m)
            return m
            
        num_rounds = int(math.log2(bracket_size))
        build_tree(num_rounds, num_rounds, 1, None)
        
        r1_matches = Match.objects.filter(tournament=category.tournament, category=category, round_number=1).order_by('position_in_bracket')
        
        for i, match in enumerate(r1_matches):
            p1 = slots[i*2]
            p2 = slots[i*2 + 1]
            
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


class CategoryPlayerInline(admin.TabularInline):
    model = CategoryPlayer
    extra = 1
    readonly_fields = ('editar_participante',)

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related('player', 'partner', 'team', 'team__captain')
            .prefetch_related('team__team_memberships__player')
        )

    def get_fields(self, request, obj=None):
        if obj is not None:
            has_legacy_doubles = obj.modality == 'duplas' and obj.players.filter(player__isnull=False, team__isnull=True).exists()
            if has_legacy_doubles:
                return ('player', 'partner', 'team', 'group_name', 'is_seed', 'seed_number', 'payment_status', 'points', 'editar_participante')
            if obj.modality in ('duplas', 'equipes'):
                return ('team', 'group_name', 'is_seed', 'seed_number', 'payment_status', 'points', 'editar_participante')
            return ('player', 'group_name', 'is_seed', 'seed_number', 'payment_status', 'points', 'editar_participante')
        return ('player', 'team', 'group_name', 'is_seed', 'seed_number', 'payment_status', 'editar_participante')

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        parent_cat = getattr(request, '_editing_category', None)
        if parent_cat and parent_cat.tournament_id:
            club_id = parent_cat.tournament.club_id
            if db_field.name in ('player', 'partner'):
                kwargs['queryset'] = Player.objects.filter(club_id=club_id).order_by('name')
            elif db_field.name == 'team':
                kwargs['queryset'] = Team.objects.filter(club_id=club_id).order_by('name')
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def editar_participante(self, obj):
        from django.urls import reverse
        from django.utils.html import format_html

        if not obj or not obj.pk:
            return "—"
        if obj.team_id:
            team_url = reverse('admin:clubs_team_change', args=[obj.team_id])
            members = [m.player.name for m in obj.team.team_memberships.all() if m.player_id]
            if not members and obj.team.captain_id:
                members = [obj.team.captain.name]
            members_txt = ', '.join(members) if members else '⚠ Sem atletas'
            is_dupla_ctx = (obj.category_id and obj.category.modality == 'duplas') or obj.team.team_type == 'dupla'
            lbl = 'Editar Dupla' if is_dupla_ctx else 'Editar Equipe'
            return format_html(
                '<div style="font-size:12px;">'
                '<a href="{}" style="font-weight:600;color:#38bdf8;text-decoration:none;">✏ {}</a>'
                '<div style="font-size:11px;opacity:.75;">{}</div>'
                '</div>',
                team_url,
                lbl,
                members_txt,
            )
        if obj.player_id:
            player_url = reverse('admin:clubs_player_change', args=[obj.player_id])
            return format_html(
                '<a href="{}" style="font-size:12px;font-weight:600;color:#38bdf8;text-decoration:none;">✏ Editar Atleta</a>',
                player_url,
            )
        return "—"
    editar_participante.short_description = "Cadastro / Elenco"


@admin.register(Category)
class CategoryAdmin(ClubScopedAdminMixin, admin.ModelAdmin):
    list_display = ('name', 'tournament', 'modality', 'inscritos_count', 'is_finished')
    list_filter = (
        ('tournament__club', admin.RelatedOnlyFieldListFilter),
        ('tournament', admin.RelatedOnlyFieldListFilter),
        'modality',
        'is_finished',
    )
    search_fields = ('name', 'tournament__name')
    readonly_fields = ('voltar_torneio',)
    fields = ('voltar_torneio', 'tournament', 'modality', 'name', 'use_limited_registrations', 'max_players', 'is_finished')
    inlines = [CategoryPlayerInline]

    def get_queryset(self, request):
        from django.db.models import Count
        return super().get_queryset(request).select_related('tournament', 'tournament__club').annotate(_inscritos_count=Count('players'))

    def inscritos_count(self, obj):
        return getattr(obj, '_inscritos_count', obj.players.count())
    inscritos_count.short_description = "Inscritos"
    inscritos_count.admin_order_field = '_inscritos_count'

    def voltar_torneio(self, obj):
        from django.urls import reverse
        from django.utils.html import format_html
        if not obj or not obj.tournament_id:
            return "—"
        t = obj.tournament
        url_name = 'admin:clubs_rankingtournament_change' if t.tournament_type == 'ranking' else 'admin:clubs_knockouttournament_change'
        t_url = reverse(url_name, args=[t.pk])
        return format_html(
            '<a href="{}" style="display:inline-flex;align-items:center;gap:6px;padding:5px 12px;border-radius:6px;'
            'background:rgba(59,130,246,.2);border:1px solid rgba(59,130,246,.45);color:#60a5fa;'
            'font-weight:600;text-decoration:none;">← Voltar para {}</a>',
            t_url,
            t.name,
        )
    voltar_torneio.short_description = "Atalho"

    def change_view(self, request, object_id, form_url='', extra_context=None):
        request._editing_category = Category.objects.select_related('tournament').filter(pk=object_id).first()
        return super().change_view(request, object_id, form_url=form_url, extra_context=extra_context)


@admin.register(CategoryPlayer)
class CategoryPlayerAdmin(ClubScopedAdminMixin, admin.ModelAdmin):
    list_display = ('participant_display', 'category', 'fee', 'payment_status', 'points', 'matches_played', 'wins', 'draws', 'losses', 'goals_for', 'goals_against', 'is_seed', 'seed_number')
    list_filter = (('category__tournament__club', admin.RelatedOnlyFieldListFilter), ('category', admin.RelatedOnlyFieldListFilter), 'payment_status', 'is_seed')
    search_fields = ('player__name', 'team__name')
    filter_horizontal = ('roster',)

    def participant_display(self, obj):
        return obj.participant_name
    participant_display.short_description = "Participante / Equipe"


class MatchGoalScorerInline(admin.TabularInline):
    model = MatchGoalScorer
    extra = 1


@admin.register(Match)
class MatchAdmin(ClubScopedAdminMixin, admin.ModelAdmin):
    change_form_template = 'admin/clubs/match/change_form.html'

    class Media:
        js = ('admin/js/match_admin.js',)

    def change_view(self, request, object_id, form_url='', extra_context=None):
        extra_context = extra_context or {}
        match = Match.objects.select_related('team_a', 'team_b').filter(pk=object_id).first()
        if match and match.is_team_match and (match.team_a_id or match.team_b_id):
            existing_scorers = {
                (s.team_id, s.player_id): s
                for s in MatchGoalScorer.objects.filter(match=match)
            }
            sumula_teams = []
            for team in [t for t in (match.team_a, match.team_b) if t]:
                memberships = list(
                    TeamMember.objects.filter(team=team)
                    .select_related('player')
                    .order_by('jersey_number', 'role', 'player__name')
                )
                seen_ids = set()
                athletes_rows = []
                total_goals = 0
                for mem in memberships:
                    seen_ids.add(mem.player_id)
                    sc = existing_scorers.get((team.id, mem.player_id))
                    g = sc.goals_or_points if sc else 0
                    total_goals += g
                    athletes_rows.append({
                        'player': mem.player,
                        'jersey_number': mem.jersey_number,
                        'role_label': mem.get_role_display(),
                        'goals': g,
                        'assists': sc.assists if sc else 0,
                        'yellow_cards': sc.yellow_cards if sc else 0,
                        'red_cards': sc.red_cards if sc else 0,
                    })
                # Inclui também atletas inscritos na súmula/roster que porventura não estejam em TeamMember
                if match.category_id:
                    cp = CategoryPlayer.objects.filter(category_id=match.category_id, team=team).prefetch_related('roster').first()
                    if cp:
                        for p in cp.roster.all():
                            if p.id not in seen_ids:
                                seen_ids.add(p.id)
                                sc = existing_scorers.get((team.id, p.id))
                                g = sc.goals_or_points if sc else 0
                                total_goals += g
                                athletes_rows.append({
                                    'player': p,
                                    'jersey_number': None,
                                    'role_label': 'Inscrito',
                                    'goals': g,
                                    'assists': sc.assists if sc else 0,
                                    'yellow_cards': sc.yellow_cards if sc else 0,
                                    'red_cards': sc.red_cards if sc else 0,
                                })
                sumula_teams.append({
                    'team': team,
                    'athletes': athletes_rows,
                    'total_goals': total_goals,
                })
            extra_context['sumula_teams'] = sumula_teams
        return super().change_view(request, object_id, form_url=form_url, extra_context=extra_context)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if request.POST.get('has_sumula_form') == '1' and obj.is_team_match:
            valid_team_ids = {tid for tid in (obj.team_a_id, obj.team_b_id) if tid}

            def _int_val(key):
                raw = (request.POST.get(key) or '').strip()
                return int(raw) if raw.isdigit() else 0

            for entry in request.POST.getlist('sumula_entries'):
                parts = entry.split('_')
                if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
                    continue
                tid, pid = int(parts[0]), int(parts[1])
                if tid not in valid_team_ids:
                    continue
                goals = _int_val(f'sumula_goals_{tid}_{pid}')
                assists = _int_val(f'sumula_assists_{tid}_{pid}')
                yellow = _int_val(f'sumula_yellow_{tid}_{pid}')
                red = _int_val(f'sumula_red_{tid}_{pid}')

                if goals > 0 or assists > 0 or yellow > 0 or red > 0:
                    MatchGoalScorer.objects.update_or_create(
                        match=obj,
                        team_id=tid,
                        player_id=pid,
                        defaults={
                            'goals_or_points': goals,
                            'assists': assists,
                            'yellow_cards': yellow,
                            'red_cards': red,
                        },
                    )
                else:
                    MatchGoalScorer.objects.filter(match=obj, team_id=tid, player_id=pid).delete()
    
    def match_name(self, obj):
        from django.utils.html import format_html
        return format_html('<span style="white-space: nowrap;">{}</span>', str(obj))
    match_name.short_description = 'Match'

    def agendamento_info(self, obj):
        from django.utils.html import format_html
        from django.utils import timezone
        if obj.schedule_status == 'agendado' and obj.scheduled_datetime:
            local_dt = timezone.localtime(obj.scheduled_datetime)
            return format_html('<span style="white-space: nowrap;"><b>{}</b></span>', local_dt.strftime('%d/%m/%Y %H:%M'))
        elif obj.schedule_status == 'aguardando_adversario' and obj.proposed_datetime:
            court_name = obj.proposed_court.name if obj.proposed_court else "Quadra indefinida"
            local_dt = timezone.localtime(obj.proposed_datetime)
            dt_str = local_dt.strftime('%d/%m/%Y %H:%M')
            status = obj.get_schedule_status_display()
            return format_html('<span style="color: #f59e0b; white-space: nowrap;">Agendamento da "{}" solicitado para "{}" - {}</span>', court_name, dt_str, status)
        return "-"
    agendamento_info.short_description = 'Data e Hora Agendada'

    def quadra_info(self, obj):
        from django.utils.html import format_html
        if obj.court:
            return format_html('<span style="white-space: nowrap;">{}</span>', obj.court.name)
        return "-"
    quadra_info.short_description = 'Quadra'
    quadra_info.admin_order_field = 'court__name'

    def stage_short(self, obj):
        from django.utils.html import format_html
        if obj.is_friendly:
            lbl = "Amistoso"
        elif obj.tournament_id and obj.tournament.tournament_type == 'knockout':
            lbl = "Mata-Mata"
        elif obj.stage == 'knockout':
            lbl = "2ª Fase"
        elif obj.tournament_id and obj.tournament.is_two_phase:
            lbl = "1ª Fase"
        else:
            lbl = "Ranking"
        return format_html('<span style="white-space: nowrap;">{}</span>', lbl)
    stage_short.short_description = 'Etapa'
    stage_short.admin_order_field = 'stage'

    def phase_short(self, obj):
        from django.utils.html import format_html
        return format_html('<span style="white-space: nowrap;">{}</span>', obj.phase or '-')
    phase_short.short_description = 'Fase'
    phase_short.admin_order_field = 'phase'

    list_display = ('match_name', 'is_friendly', 'stage_short', 'group_name', 'round_number', 'phase_short', 'quadra_info', 'agendamento_info', 'status', 'winner_display', 'tournament', 'category')
    list_filter = (
        ('club', admin.RelatedOnlyFieldListFilter),
        ('department', admin.RelatedOnlyFieldListFilter),
        ('tournament', admin.RelatedOnlyFieldListFilter),
        ('category', admin.RelatedOnlyFieldListFilter),
        ('court', admin.RelatedOnlyFieldListFilter),
        'stage',
        'group_name',
        'is_friendly',
        'friendly_status',
        'round_number', 'phase', 'status'
    )
    search_fields = ('player_a__name', 'player_a2__name', 'player_b__name', 'player_b2__name', 'team_a__name', 'team_b__name', 'court__name')

    def winner_display(self, obj):
        if obj.winner_team:
            return obj.winner_team.name
        if obj.winner and obj.winner_2:
            return f"{obj.winner.name} / {obj.winner_2.name}"
        if obj.winner:
            return obj.winner.name
        return "-"
    winner_display.short_description = "Vencedor"

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "court":
            from django.db.models import Q
            from .models import Court, Match
            match_id = request.resolver_match.kwargs.get('object_id') if request.resolver_match else None
            if match_id:
                try:
                    match_obj = Match.objects.select_related(
                        'tournament__club', 'tournament__department', 'club', 'department', 'team_a__club', 'team_a__department'
                    ).get(pk=match_id)
                    eff_club = match_obj.effective_club
                    eff_dept = match_obj.effective_department
                    if eff_club:
                        flag_filters = {}
                        if match_obj.tournament and match_obj.tournament.tournament_type == 'ranking':
                            flag_filters['is_ranking_court'] = True
                        elif match_obj.is_friendly:
                            flag_filters['is_friendly_court'] = True
                        courts = Court.for_context(eff_club, department=eff_dept, **flag_filters)
                        if match_obj.court_id:
                            courts = (courts | Court.objects.filter(pk=match_obj.court_id)).distinct()
                        kwargs["queryset"] = courts
                except Match.DoesNotExist:
                    pass
            elif not request.user.is_superuser:
                kwargs["queryset"] = Court.objects.filter(
                    Q(club__administrators=request.user) | Q(club__departments__administrators=request.user)
                ).distinct()
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        if obj is not None:
            name_a = obj.participant_a_name if (obj.team_a_id or obj.player_a_id) else "Participante A"
            name_b = obj.participant_b_name if (obj.team_b_id or obj.player_b_id) else "Participante B"
            dynamic_labels = {
                'score_a': f"Placar — {name_a}",
                'score_b': f"Placar — {name_b}",
                'penalties_a': f"Pênaltis — {name_a}",
                'penalties_b': f"Pênaltis — {name_b}",
                'sets_a': f"Sets Ganhos — {name_a}",
                'sets_b': f"Sets Ganhos — {name_b}",
                'wo_a': f"W.O. ({name_a})",
                'wo_b': f"W.O. ({name_b})",
            }
            for i in range(1, 6):
                dynamic_labels[f'set{i}_a'] = f"Set {i} — {name_a}"
                dynamic_labels[f'set{i}_b'] = f"Set {i} — {name_b}"
            for fname, flabel in dynamic_labels.items():
                if fname in form.base_fields:
                    form.base_fields[fname].label = flabel
        return form

    def get_fieldsets(self, request, obj=None):
        base = [
            ('Informações da Partida', {
                'fields': ('category', 'tournament', 'round_number', 'phase', 'status', 'position_in_bracket', 'is_bye', 'next_match')
            }),
            ('Amistoso entre Equipes (se aplicável)', {
                'fields': ('is_friendly', 'friendly_status', 'club', 'department', 'invited_by_team', 'friendly_scoring_system', 'friendly_set_format'),
                'classes': ('collapse',),
            }),
            ('Agendamento Oficial', {
                'fields': ('schedule_status', 'court', 'scheduled_datetime'),
                'description': 'Defina ou apague o agendamento da partida (quadra, data e hora).',
            }),
            ('Proposta do Atleta / Capitão (Aguardando Confirmação)', {
                'fields': ('proposed_datetime', 'proposed_court', 'proposed_by'),
                'description': 'Informações sugeridas por um atleta ou capitão via aplicativo.',
                'classes': ('collapse',),
            }),
        ]

        if obj is not None:
            is_team = obj.is_team_match
            is_direct = (obj.effective_scoring_system == 'direct_score')

            if is_team:
                base.append(('Equipes e Resultado Final', {
                    'fields': ('team_a', 'team_b', 'winner_team')
                }))
            elif obj.is_doubles_match:
                base.append(('Duplas e Resultado Final', {
                    'fields': (('player_a', 'player_a2'), ('player_b', 'player_b2'), ('winner', 'winner_2'))
                }))
            else:
                base.append(('Jogadores e Resultado Final', {
                    'fields': ('player_a', 'player_b', 'winner')
                }))

            if is_direct:
                base.append(('Placar Direto (Gols / Pontos)', {
                    'fields': (('score_a', 'wo_a'), ('score_b', 'wo_b'), 'extra_time', ('penalties_a', 'penalties_b')),
                    'description': 'Informe os gols/pontos de cada participante (e prorrogação/pênaltis se houver).',
                }))
            else:
                base.append(('Resultado por Sets (Preenchimento Rápido)', {
                    'fields': (('sets_a', 'wo_a'), ('sets_b', 'wo_b')),
                    'description': 'Preencha apenas a quantidade de sets (ex: 2 a 0). Se os games/pontos abaixo forem preenchidos, este campo será calculado automaticamente.',
                }))
                base.append(('Parciais por Games / Pontos por Set (Opcional)', {
                    'fields': (
                        ('set1_a', 'set1_b'),
                        ('set2_a', 'set2_b'),
                        ('set3_a', 'set3_b'),
                        ('set4_a', 'set4_b'),
                        ('set5_a', 'set5_b')
                    ),
                }))
            return tuple(base)

        return self.fieldsets

    fieldsets = (
        ('Informações da Partida', {
            'fields': ('category', 'tournament', 'round_number', 'phase', 'status', 'position_in_bracket', 'is_bye', 'next_match')
        }),
        ('Amistoso entre Equipes (se aplicável)', {
            'fields': ('is_friendly', 'friendly_status', 'club', 'department', 'invited_by_team', 'friendly_scoring_system'),
            'classes': ('collapse',),
        }),
        ('Agendamento Oficial', {
            'fields': ('schedule_status', 'court', 'scheduled_datetime'),
            'description': 'Defina ou apague o agendamento da partida (quadra, data e hora).',
        }),
        ('Proposta do Atleta / Capitão (Aguardando Confirmação)', {
            'fields': ('proposed_datetime', 'proposed_court', 'proposed_by'),
            'description': 'Informações sugeridas por um atleta ou capitão via aplicativo.',
            'classes': ('collapse',),
        }),
        ('Jogadores / Equipes e Resultado Final', {
            'fields': (('player_a', 'player_b', 'winner'), ('team_a', 'team_b', 'winner_team'))
        }),
        ('Placar Direto — Esportes Coletivos (Gols / Pontos)', {
            'fields': (('score_a', 'score_b'), 'extra_time', ('penalties_a', 'penalties_b')),
            'description': 'Usado em modalidades de placar direto (Futebol, Futsal, Basquete, Handebol).',
        }),
        ('Resultado por Sets (Preenchimento Rápido)', {
            'fields': (('sets_a', 'wo_a'), ('sets_b', 'wo_b')),
            'description': 'Preencha apenas a quantidade de sets (ex: 2 a 0). Se os games/pontos abaixo forem preenchidos, este campo será calculado automaticamente.',
        }),
        ('Parciais por Games / Pontos por Set (Opcional)', {
            'fields': (
                ('set1_a', 'set1_b'),
                ('set2_a', 'set2_b'),
                ('set3_a', 'set3_b'),
                ('set4_a', 'set4_b'),
                ('set5_a', 'set5_b')
            ),
        })
    )

class DepartmentForm(forms.ModelForm):
    class Meta:
        model = Department
        exclude = ('administrators',)
        widgets = {
            'image_size': forms.NumberInput(attrs={'type': 'range', 'min': '10', 'max': '300', 'step': '1'}),
        }

class DepartmentCourtInline(admin.TabularInline):
    model = Court
    fk_name = 'department'
    fields = ('name', 'is_ranking_court', 'is_knockout_court', 'is_friendly_court')
    extra = 1
    verbose_name = "Quadra / Campo do Esporte"
    verbose_name_plural = "Quadras / Campos do Esporte"


@admin.register(Department)
class DepartmentAdmin(ClubScopedAdminMixin, admin.ModelAdmin):
    class Media:
        js = ('admin/js/slider_preview.js', 'admin/js/dept_preview.js')
        
    form = DepartmentForm
    list_display = ('name', 'club', 'sport_type', 'is_active')
    list_filter = ('club', 'sport_type', 'is_active')
    search_fields = ('name',)
    filter_horizontal = ('administrators',)
    inlines = [DepartmentCourtInline]

    def save_formset(self, request, form, formset, change):
        instances = formset.save(commit=False)
        for obj in instances:
            if isinstance(obj, Court) and not obj.club_id:
                obj.club = form.instance.club
            obj.save()
        for obj in formset.deleted_objects:
            obj.delete()
        formset.save_m2m()

