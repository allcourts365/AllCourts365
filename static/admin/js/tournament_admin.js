document.addEventListener('DOMContentLoaded', function() {
    var typeField = document.getElementById('id_tournament_type');
    var schedulingField = document.getElementById('id_allow_player_scheduling');
    var resultsField = document.getElementById('id_allow_player_results');

    function checkKnockoutRule(event) {
        // If tournament type is knockout or it's implicitly a knockout form (if typeField is hidden/missing but it's KnockoutTournament)
        var isKnockout = false;
        if (typeField) {
            isKnockout = (typeField.value === 'knockout');
        } else {
            // Check body class or form to guess if it's knockout tournament admin
            if (document.body.classList.contains('model-knockouttournament')) {
                isKnockout = true;
            }
        }

        if (isKnockout && event.target.checked) {
            if (!confirm('Atenção: Em Torneios Eliminatórios o padrão é que somente o administrador gerencie agendamento e resultados. Deseja realmente habilitar esta opção neste torneio?')) {
                event.target.checked = false;
            }
        }
    }

    if (schedulingField) {
        schedulingField.addEventListener('change', checkKnockoutRule);
    }
    
    if (resultsField) {
        resultsField.addEventListener('change', checkKnockoutRule);
    }
    
    // Also run on type change
    if (typeField) {
        typeField.addEventListener('change', function() {
            if (typeField.value === 'knockout') {
                if (schedulingField && schedulingField.checked) {
                    alert('Atenção: Para Torneio Eliminatório é melhor que o agendamento e lançamento de resultados sejam gerenciados pelo administrador.');
                    schedulingField.checked = false;
                }
                if (resultsField && resultsField.checked) {
                    resultsField.checked = false;
                }
            }
        });
    }

    // Dynamic UI based on Sistema de Placar (direct_score vs sets_games / sets_points)
    var scoringField = document.getElementById('id_scoring_system');
    var setFormatField = document.getElementById('id_set_format');

    function rowOf(id) {
        var el = document.getElementById(id);
        return el ? el.closest('.form-row') : null;
    }

    function syncScoringUI() {
        if (!scoringField) return;
        var isDirect = (scoringField.value === 'direct_score');

        // 1. Formato de Sets: oculto e limpo em Placar Direto
        var setFormatRow = rowOf('id_set_format') || document.querySelector('.field-set_format');
        if (setFormatRow) {
            setFormatRow.style.display = isDirect ? 'none' : '';
        }
        if (setFormatField && isDirect) {
            setFormatField.value = '';
        }

        // 2. Pontuação por Vitória / Derrota / Empate: visível apenas em Placar Direto
        var directPtsRow = rowOf('id_points_team_win');
        if (directPtsRow) {
            directPtsRow.style.display = isDirect ? '' : 'none';
        }

        // 3. Pontuação por Resultado de Sets (2x0 / 2x1): visível apenas em modalidades por sets
        var setPtsRows = [
            rowOf('id_use_points_by_set'),
            rowOf('id_points_winner_2x0'),
            rowOf('id_points_loser_2x1')
        ];
        setPtsRows.forEach(function(r) {
            if (r) {
                r.style.display = isDirect ? 'none' : '';
            }
        });
        var useSetCheckbox = document.getElementById('id_use_points_by_set');
        if (useSetCheckbox && isDirect) {
            useSetCheckbox.checked = false;
        }
    }

    if (scoringField) {
        syncScoringUI();
        scoringField.addEventListener('change', syncScoringUI);
    }

    // ── Configurador Inteligente: Modelo de Disputa Sazonal (Duas Fases) ──
    var seasonFormatField = document.getElementById('id_season_format');
    var useGroupsField = document.getElementById('id_use_groups');
    var numGroupsField = document.getElementById('id_num_groups');
    var turnsField = document.getElementById('id_group_stage_turns');
    var koSizeField = document.getElementById('id_knockout_stage_size');
    var qpgField = document.getElementById('id_qualifiers_per_group');
    var includeWcField = document.getElementById('id_include_best_wildcards');
    var wcCountField = document.getElementById('id_wildcard_count');
    var koLegsField = document.getElementById('id_knockout_legs');
    var finalSingleField = document.getElementById('id_knockout_final_single_leg');

    if (seasonFormatField) {
        var twoPhaseFieldset = seasonFormatField.closest('fieldset');
        var diagBox = document.createElement('div');
        diagBox.id = 'two-phase-live-diagnosis';
        diagBox.style.cssText = 'margin: 12px 10px 14px; padding: 12px 16px; border-radius: 8px; font-size: 13px; line-height: 1.5; display: none;';
        if (twoPhaseFieldset) {
            twoPhaseFieldset.appendChild(diagBox);
        }

        function fieldBox(el) {
            if (!el) return null;
            return el.closest('.fieldBox') || el.closest('.form-row');
        }

        function syncTwoPhaseUI() {
            var isTwoPhase = (seasonFormatField.value === 'duas_fases');
            var extraRows = [
                rowOf('id_use_groups'),
                rowOf('id_group_stage_turns'),
                rowOf('id_qualifiers_per_group'),
                rowOf('id_knockout_legs')
            ];
            extraRows.forEach(function(r) {
                if (r) r.style.display = isTwoPhase ? '' : 'none';
            });

            if (!isTwoPhase) {
                diagBox.style.display = 'none';
                return;
            }

            var useGroups = useGroupsField ? useGroupsField.checked : false;
            var ng = parseInt(numGroupsField ? numGroupsField.value : '2', 10) || 0;
            var koSize = parseInt(koSizeField ? koSizeField.value : '8', 10) || 8;
            var qpg = parseInt(qpgField ? qpgField.value : '2', 10) || 0;
            var includeWc = includeWcField ? includeWcField.checked : false;
            var turns = parseInt(turnsField ? turnsField.value : '1', 10) || 1;
            var legs = parseInt(koLegsField ? koLegsField.value : '1', 10) || 1;

            var numGroupsBox = fieldBox(numGroupsField);
            var qpgBox = fieldBox(qpgField);
            var includeWcBox = fieldBox(includeWcField);
            var wcCountBox = fieldBox(wcCountField);
            var finalSingleBox = fieldBox(finalSingleField);

            if (numGroupsBox) numGroupsBox.style.display = useGroups ? '' : 'none';
            if (finalSingleBox) finalSingleBox.style.display = (legs === 2) ? '' : 'none';

            var koLabel = koSize === 4 ? 'Semifinais → Final' : (koSize === 16 ? 'Oitavas → Quartas → Semis → Final' : 'Quartas de Final → Semifinais → Final');
            var turnLabel = turns === 2 ? 'Turno e Returno' : 'Turno Único';
            var legsLabel = legs === 2
                ? ('Ida e Volta' + (finalSingleField && finalSingleField.checked ? ' (Final jogo único)' : ' (incluindo Final)'))
                : 'Jogo Único';

            diagBox.style.display = 'block';

            if (!useGroups) {
                if (qpgField) qpgField.value = koSize;
                if (includeWcField) includeWcField.checked = false;
                if (wcCountField) wcCountField.value = 0;
                if (qpgBox) qpgBox.style.display = 'none';
                if (includeWcBox) includeWcBox.style.display = 'none';
                if (wcCountBox) wcCountBox.style.display = 'none';

                diagBox.style.background = 'rgba(16, 185, 129, 0.14)';
                diagBox.style.border = '1px solid rgba(16, 185, 129, 0.5)';
                diagBox.style.color = '#6ee7b7';
                diagBox.innerHTML =
                    '<strong>✅ Configuração Pronta (Grupo Único):</strong> Todos contra todos (' + turnLabel + '). ' +
                    'Ao término da 1ª fase, os <strong>' + koSize + ' melhores</strong> avançam automaticamente para o Mata-Mata (' + koLabel + ' • ' + legsLabel + ').';
                return;
            }

            // Com Grupos ativos
            if (qpgBox) qpgBox.style.display = '';

            if (ng < 2) {
                if (includeWcBox) includeWcBox.style.display = 'none';
                if (wcCountBox) wcCountBox.style.display = 'none';
                diagBox.style.background = 'rgba(239, 68, 68, 0.14)';
                diagBox.style.border = '1px solid rgba(239, 68, 68, 0.5)';
                diagBox.style.color = '#fca5a5';
                diagBox.innerHTML = '<strong>❌ Atenção:</strong> Informe pelo menos <strong>2 grupos</strong> (ou desmarque "Dividir em Grupos" para Grupo Único).';
                return;
            }
            if (qpg < 1) {
                if (includeWcBox) includeWcBox.style.display = 'none';
                if (wcCountBox) wcCountBox.style.display = 'none';
                diagBox.style.background = 'rgba(239, 68, 68, 0.14)';
                diagBox.style.border = '1px solid rgba(239, 68, 68, 0.5)';
                diagBox.style.color = '#fca5a5';
                diagBox.innerHTML = '<strong>❌ Atenção:</strong> Informe pelo menos <strong>1 classificado direto</strong> por grupo.';
                return;
            }

            var directTotal = ng * qpg;
            var nextRank = qpg + 1;

            if (directTotal === koSize) {
                if (includeWcField) includeWcField.checked = false;
                if (wcCountField) wcCountField.value = 0;
                if (includeWcBox) includeWcBox.style.display = 'none';
                if (wcCountBox) wcCountBox.style.display = 'none';

                diagBox.style.background = 'rgba(16, 185, 129, 0.14)';
                diagBox.style.border = '1px solid rgba(16, 185, 129, 0.5)';
                diagBox.style.color = '#6ee7b7';
                diagBox.innerHTML =
                    '<strong>✅ Configuração Perfeita:</strong> ' + ng + ' grupos × ' + qpg + ' classificados = <strong>' + directTotal + ' vagas exatas</strong> (' + turnLabel + '). ' +
                    '2ª Fase: ' + koLabel + ' • ' + legsLabel + '.';
                return;
            }

            if (directTotal > koSize) {
                if (includeWcField) includeWcField.checked = false;
                if (wcCountField) wcCountField.value = 0;
                if (includeWcBox) includeWcBox.style.display = 'none';
                if (wcCountBox) wcCountBox.style.display = 'none';

                var sugestoes = [];
                var maxQpg = Math.floor(koSize / ng);
                if (maxQpg >= 1) sugestoes.push('reduzir para <strong>' + maxQpg + ' classificado(s) por grupo</strong>');
                if (koSize < 16 && directTotal <= 16) sugestoes.push('alterar a 2ª fase para <strong>16 classificados</strong>');

                diagBox.style.background = 'rgba(239, 68, 68, 0.14)';
                diagBox.style.border = '1px solid rgba(239, 68, 68, 0.5)';
                diagBox.style.color = '#fca5a5';
                diagBox.innerHTML =
                    '<strong>❌ Excesso de Classificados:</strong> ' + ng + ' grupos × ' + qpg + ' por grupo = <strong>' + directTotal + '</strong>, ' +
                    'mas a 2ª fase escolhida suporta <strong>' + koSize + ' vagas</strong>.' +
                    (sugestoes.length ? '<br>💡 Sugestão: ' + sugestoes.join(' ou ') + '.' : '');
                return;
            }

            // directTotal < koSize -> faltam vagas!
            var missing = koSize - directTotal;
            if (missing > ng) {
                if (includeWcField) includeWcField.checked = false;
                if (wcCountField) wcCountField.value = 0;
                if (includeWcBox) includeWcBox.style.display = 'none';
                if (wcCountBox) wcCountBox.style.display = 'none';

                diagBox.style.background = 'rgba(239, 68, 68, 0.14)';
                diagBox.style.border = '1px solid rgba(239, 68, 68, 0.5)';
                diagBox.style.color = '#fca5a5';
                diagBox.innerHTML =
                    '<strong>❌ Vagas Insuficientes mesmo com Repescagem:</strong> ' + ng + ' grupos × ' + qpg + ' = <strong>' + directTotal + '</strong> diretos. ' +
                    'Faltam <strong>' + missing + ' vagas</strong> para fechar ' + koSize + ', mas só existem no máximo <strong>' + ng + ' equipes em ' + nextRank + 'º lugar</strong>.' +
                    '<br>💡 Ajuste a quantidade de grupos, aumente os classificados por grupo ou escolha uma 2ª fase compatível.';
                return;
            }

            // Faltam vagas, mas pode completar com os `missing` melhores `nextRank`º colocados!
            if (includeWcBox) includeWcBox.style.display = '';
            if (wcCountBox) wcCountBox.style.display = '';
            if (wcCountField) wcCountField.value = includeWc ? missing : 0;

            var wcLabelEl = includeWcBox ? includeWcBox.querySelector('label') : null;
            if (wcLabelEl) {
                wcLabelEl.textContent = 'Inserir os ' + missing + ' melhor(es) ' + nextRank + 'º colocado(s) para completar ' + koSize + ' vagas?';
            }

            if (!includeWc) {
                diagBox.style.background = 'rgba(245, 158, 11, 0.16)';
                diagBox.style.border = '1px solid rgba(245, 158, 11, 0.6)';
                diagBox.style.color = '#fde68a';
                diagBox.innerHTML =
                    '<strong>⚠️ Classificados Insuficientes para a 2ª Fase:</strong> ' + ng + ' grupos × ' + qpg + ' = <strong>' + directTotal + ' classificados diretos</strong> ' +
                    '(faltam <strong>' + missing + ' vaga(s)</strong> para fechar ' + koSize + ').<br>' +
                    'Deseja inserir os <strong>' + missing + ' melhor(es) ' + nextRank + 'º colocado(s)</strong> entre os grupos para completar o mata-mata? ' +
                    '<button type="button" id="btn-accept-wildcards" style="margin-left:8px; margin-top:6px; padding:5px 12px; border-radius:6px; border:none; background:#f59e0b; color:#111827; font-weight:700; cursor:pointer;">' +
                    'Sim, incluir os ' + missing + ' melhores ' + nextRank + 'º colocados</button>';
                var acceptBtn = document.getElementById('btn-accept-wildcards');
                if (acceptBtn) {
                    acceptBtn.addEventListener('click', function() {
                        if (includeWcField) {
                            includeWcField.checked = true;
                            syncTwoPhaseUI();
                        }
                    });
                }
            } else {
                diagBox.style.background = 'rgba(16, 185, 129, 0.14)';
                diagBox.style.border = '1px solid rgba(16, 185, 129, 0.5)';
                diagBox.style.color = '#6ee7b7';
                diagBox.innerHTML =
                    '<strong>✅ Configuração Completa com Repescagem:</strong> ' + directTotal + ' diretos (' + ng + ' grupos × ' + qpg + ') + ' +
                    '<strong>' + missing + ' melhor(es) ' + nextRank + 'º colocado(s)</strong> = <strong>' + koSize + ' classificados</strong> (' + turnLabel + '). ' +
                    '2ª Fase: ' + koLabel + ' • ' + legsLabel + '.';
            }
        }

        if (useGroupsField) {
            useGroupsField.addEventListener('change', function() {
                if (useGroupsField.checked && qpgField) {
                    var koSizeNow = parseInt(koSizeField ? koSizeField.value : '8', 10) || 8;
                    var ngNow = Math.max(2, parseInt(numGroupsField ? numGroupsField.value : '2', 10) || 2);
                    if (numGroupsField && (parseInt(numGroupsField.value, 10) || 0) < 2) {
                        numGroupsField.value = 2;
                    }
                    if ((parseInt(qpgField.value, 10) || 0) >= koSizeNow) {
                        qpgField.value = Math.max(1, Math.floor(koSizeNow / ngNow));
                    }
                }
            });
        }
        [seasonFormatField, useGroupsField, numGroupsField, turnsField, koSizeField, qpgField, includeWcField, koLegsField, finalSingleField].forEach(function(el) {
            if (el) {
                el.addEventListener('change', syncTwoPhaseUI);
                el.addEventListener('input', syncTwoPhaseUI);
            }
        });
        syncTwoPhaseUI();
    }

    // Move TournamentFeeInline (taxas) right above fee_observation
    var feeObservationField = document.querySelector('.field-fee_observation');
    var allInlines = document.querySelectorAll('.inline-group');
    var feeInline = null;
    
    // Find the inline group whose h2 contains "Taxas de Inscrição"
    allInlines.forEach(function(inline) {
        var h2 = inline.querySelector('h2');
        if (h2 && h2.textContent.includes('Taxas de Inscrição')) {
            feeInline = inline;
        }
    });

    if (feeInline && feeObservationField) {
        feeObservationField.parentNode.insertBefore(feeInline, feeObservationField);
        // Tweak styles to look integrated within the fieldset
        feeInline.style.margin = '15px 0 20px 0';
        feeInline.style.boxShadow = 'none';
        feeInline.style.border = 'none';
        feeInline.style.padding = '0';
    }

    // Logic for CategoryInline (use_limited_registrations -> max_players)
    function toggleMaxPlayers(row) {
        var checkbox = row.querySelector('input[name$="-use_limited_registrations"]');
        var maxPlayersInput = row.querySelector('input[name$="-max_players"]');
        if (checkbox && maxPlayersInput) {
            maxPlayersInput.disabled = !checkbox.checked;
            if (!checkbox.checked) {
                maxPlayersInput.value = '';
                maxPlayersInput.title = 'Ative a opção ao lado para usar limite de inscritos';
            } else {
                maxPlayersInput.title = '';
            }
        }
    }

    function initCategoryRows() {
        var categoryRows = document.querySelectorAll('.inline-related.tabular table tbody tr.form-row, .inline-group[id="categories-group"] .inline-related');
        categoryRows.forEach(function(row) {
            // Only apply if this row belongs to categories
            var checkbox = row.querySelector('input[name^="categories-"][name$="-use_limited_registrations"]');
            if (checkbox) {
                toggleMaxPlayers(row);
                // Remove existing listener to prevent duplicates if called multiple times
                var newCheckbox = checkbox.cloneNode(true);
                checkbox.parentNode.replaceChild(newCheckbox, checkbox);
                newCheckbox.addEventListener('change', function() {
                    toggleMaxPlayers(row);
                });
            }
        });
    }

    initCategoryRows();

    if (typeof django !== 'undefined' && django.jQuery) {
        django.jQuery(document).on('formset:added', function(event, $row, formsetName) {
            if (formsetName === 'categories') {
                initCategoryRows();
            }
        });
    }

    // ── Helpers compartilhados para os painéis inline de Categorias ──
    function getCsrfToken() {
        var inp = document.querySelector('input[name="csrfmiddlewaretoken"]');
        return inp ? inp.value : '';
    }

    function escapeHtml(str) {
        var div = document.createElement('div');
        div.textContent = str == null ? '' : String(str);
        return div.innerHTML;
    }

    function normSearch(str) {
        return (str || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
    }

    function closeSiblingDrawer(tr, cls, btnSel, chevSel, defaultBorder, defaultBg) {
        var sib = tr.nextElementSibling;
        while (sib && (sib.classList.contains('cat-inscritos-drawer-row') || sib.classList.contains('cat-matches-drawer-row'))) {
            if (sib.classList.contains(cls)) {
                sib.style.display = 'none';
            }
            sib = sib.nextElementSibling;
        }
        var otherBtn = tr.querySelector(btnSel);
        if (otherBtn) {
            var ch = otherBtn.querySelector(chevSel);
            if (ch) ch.textContent = '▾';
            otherBtn.style.borderColor = defaultBorder;
            otherBtn.style.background = defaultBg;
        }
    }

    function findCategoryDrawer(tr, cls) {
        var sib = tr.nextElementSibling;
        while (sib && (sib.classList.contains('cat-inscritos-drawer-row') || sib.classList.contains('cat-matches-drawer-row'))) {
            if (sib.classList.contains(cls)) return sib;
            sib = sib.nextElementSibling;
        }
        return null;
    }

    // ── Drawer full-width para Inscritos de cada Categoria ──
    document.addEventListener('click', function(e) {
        var btn = e.target.closest('.cat-inscritos-toggle');
        if (!btn) return;
        e.preventDefault();

        var tr = btn.closest('tr');
        if (!tr) return;

        closeSiblingDrawer(tr, 'cat-matches-drawer-row', '.cat-matches-toggle', '.cat-mchev', 'rgba(16,185,129,.38)', 'rgba(16,185,129,.14)');

        var chev = btn.querySelector('.cat-chev');
        var existing = findCategoryDrawer(tr, 'cat-inscritos-drawer-row');
        if (existing) {
            var isHidden = (existing.style.display === 'none');
            existing.style.display = isHidden ? '' : 'none';
            if (chev) chev.textContent = isHidden ? '▴' : '▾';
            btn.style.borderColor = isHidden ? 'rgba(59,130,246,.7)' : 'rgba(148,163,184,.32)';
            btn.style.background = isHidden ? 'rgba(59,130,246,.22)' : 'rgba(148,163,184,.14)';
            return;
        }

        var container = btn.parentElement;
        var tpl = container ? container.querySelector('template.cat-inscritos-tpl') : null;
        if (!tpl) return;

        var drawerTr = document.createElement('tr');
        drawerTr.className = 'cat-inscritos-drawer-row';
        var td = document.createElement('td');
        td.colSpan = Math.max(tr.cells.length, 10);
        td.style.cssText = 'padding: 2px 10px 14px 10px !important; border-top: none !important; background: transparent !important; text-align: left;';
        td.appendChild(tpl.content.cloneNode(true));
        drawerTr.appendChild(td);

        tr.parentNode.insertBefore(drawerTr, tr.nextSibling);
        if (chev) chev.textContent = '▴';
        btn.style.borderColor = 'rgba(59,130,246,.7)';
        btn.style.background = 'rgba(59,130,246,.22)';
    });

    // ── Integra a barra de geração no rodapé da caixa CATEGORIAS ──
    var catActionsBar = document.getElementById('ac-cat-actions-bar');
    var catGroup = document.getElementById('categories-group');
    if (catActionsBar && catGroup) {
        var catModule = catGroup.querySelector('.tabular.inline-related fieldset.module') || catGroup.querySelector('.inline-related');
        if (catModule) {
            catModule.appendChild(catActionsBar);
        }
    }

    // ── Helpers do drawer de Inscritos (Adicionar, Criar Novo, Editar Badges, Elenco) ──
    function renderSelectOptions(selectEl, items, query, createBtnEl) {
        var q = normSearch(query);
        var trimmed = (query || '').trim();
        var filtered = q ? items.filter(function(it) {
            return normSearch(it.name + ' ' + (it.extra || '')).indexOf(q) !== -1;
        }) : items;
        var html = '<option value="">-- Selecione (' + filtered.length + ' disponível) --</option>';
        filtered.forEach(function(it) {
            var lbl = it.extra ? (it.name + ' (' + it.extra + ')') : it.name;
            html += '<option value="' + it.id + '">' + escapeHtml(lbl) + '</option>';
        });
        selectEl.innerHTML = html;
        if (filtered.length === 1) {
            selectEl.value = String(filtered[0].id);
        }
        if (createBtnEl) {
            var exactMatch = items.some(function(it) { return normSearch(it.name) === q; });
            if (trimmed.length >= 2 && !exactMatch) {
                createBtnEl.style.display = 'inline-flex';
                createBtnEl.textContent = '+ Cadastrar "' + trimmed + '"';
                createBtnEl.dataset.newName = trimmed;
            } else {
                createBtnEl.style.display = 'none';
                createBtnEl.dataset.newName = '';
            }
        }
    }

    function updateCatCounts(drawerBox, catCount, tournamentCount) {
        var catId = drawerBox.dataset.catId;
        var headerCount = drawerBox.querySelector('.cat-header-count');
        if (headerCount) headerCount.textContent = catCount;

        var toggleBtn = document.querySelector('.cat-inscritos-toggle[data-cat-id="' + catId + '"]');
        if (toggleBtn) {
            var tc = toggleBtn.querySelector('.cat-toggle-count');
            if (tc) tc.textContent = catCount;
        }
        var footerStat = document.getElementById('ac-stat-participants');
        if (footerStat && typeof tournamentCount === 'number') {
            footerStat.textContent = '👥 ' + tournamentCount + ' inscrito(s)';
        }
    }

    function renumberRows(listEl) {
        var rows = listEl.querySelectorAll('.cat-inscrito-wrap');
        rows.forEach(function(r, i) {
            var idxEl = r.querySelector('.cat-row-idx');
            if (idxEl) idxEl.textContent = '#' + (i + 1);
        });
    }

    function loadOptionsForDrawer(drawerBox, forceReload) {
        var selectEl = drawerBox.querySelector('.cat-add-select');
        var filterEl = drawerBox.querySelector('.cat-add-filter');
        var createBtn = drawerBox.querySelector('.cat-create-new-btn');
        if (!selectEl) return;
        if (!forceReload && selectEl._loadedItems) {
            renderSelectOptions(selectEl, selectEl._loadedItems, filterEl ? filterEl.value : '', createBtn);
            return;
        }
        selectEl.innerHTML = '<option value="">Carregando...</option>';
        fetch(drawerBox.dataset.optionsUrl, { credentials: 'same-origin' })
            .then(function(r) { return r.json(); })
            .then(function(data) {
                if (!data.ok) {
                    selectEl.innerHTML = '<option value="">' + escapeHtml(data.error || 'Erro ao carregar') + '</option>';
                    return;
                }
                selectEl._loadedItems = data.items || [];
                renderSelectOptions(selectEl, selectEl._loadedItems, filterEl ? filterEl.value : '', createBtn);
            })
            .catch(function() {
                selectEl.innerHTML = '<option value="">Erro ao carregar participantes</option>';
            });
    }

    function buildParticipantWrap(en, idxNum) {
        var isApproved = (en.payment_status === 'approved');
        var grpHtml =
            '<button type="button" class="cat-badge-group" data-edit-url="' + escapeHtml(en.edit_url) + '" data-group="' + escapeHtml(en.group_name || '') + '" ' +
            'title="Clique para definir ou alterar o grupo" style="cursor:pointer;padding:1px 7px;border-radius:4px;' +
            'border:1px solid ' + (en.group_name ? 'rgba(99,102,241,.45)' : 'rgba(148,163,184,.25)') + ';' +
            'background:' + (en.group_name ? 'rgba(99,102,241,.22)' : 'rgba(148,163,184,.08)') + ';' +
            'color:' + (en.group_name ? '#a5b4fc' : 'rgba(203,213,225,.65)') + ';font-size:11px;font-weight:600;white-space:nowrap;">' +
            (en.group_name ? ('Grupo ' + escapeHtml(en.group_name)) : '+ Grupo') + '</button>';

        var seedHtml =
            '<button type="button" class="cat-badge-seed" data-edit-url="' + escapeHtml(en.edit_url) + '" data-is-seed="' + (en.is_seed ? '1' : '0') + '" ' +
            'title="Clique para marcar/desmarcar Cabeça de Chave" style="cursor:pointer;padding:1px 7px;border-radius:4px;' +
            'border:1px solid ' + (en.is_seed ? 'rgba(245,158,11,.5)' : 'rgba(148,163,184,.25)') + ';' +
            'background:' + (en.is_seed ? 'rgba(245,158,11,.22)' : 'rgba(148,163,184,.08)') + ';' +
            'color:' + (en.is_seed ? '#fbbf24' : 'rgba(203,213,225,.6)') + ';font-size:11px;font-weight:600;white-space:nowrap;">' +
            (en.is_seed ? (en.seed_number ? ('★ CS #' + en.seed_number) : '★ CS') : '☆ CS') + '</button>';

        var payHtml =
            '<button type="button" class="cat-badge-payment" data-edit-url="' + escapeHtml(en.edit_url) + '" data-status="' + escapeHtml(en.payment_status || 'approved') + '" ' +
            'title="Clique para alternar Confirmada / Pendente" style="cursor:pointer;padding:1px 7px;border-radius:4px;' +
            'border:1px solid ' + (isApproved ? 'rgba(16,185,129,.4)' : 'rgba(239,68,68,.45)') + ';' +
            'background:' + (isApproved ? 'rgba(16,185,129,.14)' : 'rgba(239,68,68,.18)') + ';' +
            'color:' + (isApproved ? '#6ee7b7' : '#fca5a5') + ';font-size:11px;font-weight:600;white-space:nowrap;">' +
            (isApproved ? '✓ Confirmada' : escapeHtml(en.payment_status_display || 'Pendente')) + '</button>';

        var subHtml = '';
        if (en.sub_text) {
            subHtml = '<span class="cat-team-members-text" style="font-size:12px;opacity:.78;">— ' + escapeHtml(en.sub_text) + '</span>';
        } else if (en.sub_missing) {
            subHtml = '<span class="cat-team-members-text" style="font-size:12px;color:#fbbf24;">⚠ Sem atletas vinculados</span>';
        }

        var rosterBtnHtml = '';
        if (en.team_id && en.roster_url) {
            rosterBtnHtml =
                '<button type="button" class="cat-team-roster-btn" data-team-id="' + en.team_id + '" ' +
                'data-roster-url="' + escapeHtml(en.roster_url) + '" data-roster-add-url="' + escapeHtml(en.roster_add_url) + '" ' +
                'style="cursor:pointer;padding:3px 9px;border-radius:5px;background:rgba(16,185,129,.16);' +
                'border:1px solid rgba(16,185,129,.4);font-size:12px;font-weight:600;color:#6ee7b7;white-space:nowrap;">' +
                '👥 Elenco</button>';
        }

        var wrap = document.createElement('div');
        wrap.className = 'cat-inscrito-wrap';
        wrap.dataset.cpId = en.cp_id;
        wrap.style.borderBottom = '1px solid rgba(255,255,255,.07)';
        wrap.innerHTML =
            '<div class="cat-inscrito-row" style="display:flex;align-items:center;justify-content:space-between;gap:12px;padding:7px 14px;width:100%;box-sizing:border-box;flex-wrap:wrap;">' +
                '<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;min-width:0;flex:1;">' +
                    '<span class="cat-row-idx" style="font-size:11px;opacity:.5;min-width:22px;font-variant-numeric:tabular-nums;">#' + idxNum + '</span>' +
                    '<span style="font-weight:600;font-size:13px;">' + escapeHtml(en.name) + '</span> ' +
                    grpHtml + ' ' + seedHtml + ' ' + payHtml + ' ' + subHtml +
                '</div>' +
                '<div style="display:flex;align-items:center;gap:6px;flex-shrink:0;">' +
                    rosterBtnHtml + ' ' +
                    '<a href="' + escapeHtml(en.entity_url) + '" style="padding:3px 9px;border-radius:5px;background:rgba(56,189,248,.14);border:1px solid rgba(56,189,248,.35);font-size:12px;font-weight:600;color:#38bdf8;text-decoration:none;white-space:nowrap;">✏ ' + escapeHtml(en.entity_label) + '</a>' +
                    '<a href="' + escapeHtml(en.cp_url) + '" style="padding:3px 8px;border-radius:5px;background:rgba(148,163,184,.14);border:1px solid rgba(148,163,184,.3);font-size:12px;color:#cbd5e1;text-decoration:none;white-space:nowrap;" title="Abrir tela avançada da inscrição">⚙</a>' +
                    '<button type="button" class="cat-remove-participant" data-remove-url="' + escapeHtml(en.remove_url) + '" data-name="' + escapeHtml(en.name) + '" title="Remover da categoria" style="cursor:pointer;padding:3px 8px;border-radius:5px;background:rgba(239,68,68,.14);border:1px solid rgba(239,68,68,.35);color:#fca5a5;font-size:12px;font-weight:700;line-height:1.2;">✕</button>' +
                '</div>' +
            '</div>' +
            '<div class="cat-team-roster-panel" style="display:none;padding:8px 14px 10px 44px;background:rgba(15,23,42,.45);border-top:1px dashed rgba(148,163,184,.2);"></div>';
        return wrap;
    }

    function submitAddParticipant(drawerBox, useNewName) {
        var selectEl = drawerBox.querySelector('.cat-add-select');
        var groupEl = drawerBox.querySelector('.cat-add-group');
        var seedEl = drawerBox.querySelector('.cat-add-seed');
        var filterEl = drawerBox.querySelector('.cat-add-filter');
        var createBtn = drawerBox.querySelector('.cat-create-new-btn');
        var confirmBtn = drawerBox.querySelector('.cat-confirm-add-btn');
        var msgEl = drawerBox.querySelector('.cat-add-msg');

        var fd = new FormData();
        if (useNewName) {
            var newName = (createBtn && createBtn.dataset.newName) || (filterEl ? filterEl.value.trim() : '');
            if (!newName) {
                if (msgEl) { msgEl.style.color = '#fbbf24'; msgEl.textContent = 'Digite um nome para cadastrar.'; }
                return;
            }
            fd.append('new_name', newName);
        } else {
            if (!selectEl || !selectEl.value) {
                if (msgEl) { msgEl.style.color = '#fbbf24'; msgEl.textContent = 'Selecione um participante ou digite um novo nome.'; }
                return;
            }
            fd.append('participant_id', selectEl.value);
        }
        fd.append('group_name', groupEl ? groupEl.value : '');
        if (seedEl && seedEl.checked) fd.append('is_seed', '1');

        if (confirmBtn) confirmBtn.disabled = true;
        if (createBtn) createBtn.disabled = true;
        if (msgEl) { msgEl.style.color = '#93c5fd'; msgEl.textContent = useNewName ? 'Cadastrando...' : 'Adicionando...'; }

        fetch(drawerBox.dataset.addUrl, {
            method: 'POST',
            credentials: 'same-origin',
            headers: { 'X-CSRFToken': getCsrfToken() },
            body: fd
        })
            .then(function(r) { return r.json(); })
            .then(function(data) {
                if (confirmBtn) confirmBtn.disabled = false;
                if (createBtn) createBtn.disabled = false;
                if (!data.ok) {
                    if (msgEl) { msgEl.style.color = '#fca5a5'; msgEl.textContent = data.error || 'Erro ao adicionar.'; }
                    return;
                }
                var listEl = drawerBox.querySelector('.cat-inscritos-list');
                var emptyMsg = listEl.querySelector('.cat-empty-msg');
                if (emptyMsg) emptyMsg.remove();

                var wrap = buildParticipantWrap(data.entry, data.cat_count);
                listEl.appendChild(wrap);
                renumberRows(listEl);
                updateCatCounts(drawerBox, data.cat_count, data.tournament_count);

                if (!useNewName && selectEl && selectEl._loadedItems) {
                    var addedId = parseInt(selectEl.value, 10);
                    selectEl._loadedItems = selectEl._loadedItems.filter(function(it) { return it.id !== addedId; });
                }
                if (filterEl) filterEl.value = '';
                if (groupEl) groupEl.value = '';
                if (seedEl) seedEl.checked = false;
                renderSelectOptions(selectEl, selectEl._loadedItems || [], '', createBtn);
                if (msgEl) { msgEl.style.color = '#4ade80'; msgEl.textContent = useNewName ? '✓ Cadastrado e inscrito!' : '✓ Adicionado!'; }
            })
            .catch(function() {
                if (confirmBtn) confirmBtn.disabled = false;
                if (createBtn) createBtn.disabled = false;
                if (msgEl) { msgEl.style.color = '#fca5a5'; msgEl.textContent = 'Erro de conexão.'; }
            });
    }

    // ── Helpers do Elenco inline de Duplas / Equipes ──
    function renderTeamRosterPanel(panelEl, data, addUrl) {
        var chipsHtml = '';
        if (data.members && data.members.length) {
            data.members.forEach(function(m) {
                chipsHtml +=
                    '<span style="display:inline-flex;align-items:center;gap:6px;padding:3px 9px;border-radius:999px;' +
                    'background:rgba(56,189,248,.16);border:1px solid rgba(56,189,248,.38);font-size:12px;font-weight:600;color:#bae6fd;">' +
                    (m.is_captain ? '👑 ' : '') + escapeHtml(m.name) +
                    '<button type="button" class="cat-roster-remove-btn" data-remove-url="' + escapeHtml(m.remove_url) + '" ' +
                    'title="Remover atleta do elenco" style="cursor:pointer;background:none;border:none;color:#fca5a5;font-weight:700;padding:0 2px;font-size:12px;">✕</button>' +
                    '</span>';
            });
        } else {
            chipsHtml = '<span style="font-size:12px;color:#fbbf24;">Nenhum atleta vinculado ainda. Adicione abaixo:</span>';
        }

        panelEl.innerHTML =
            '<div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:8px;">' +
                '<span style="font-size:11.5px;font-weight:700;color:#6ee7b7;margin-right:4px;">Elenco:</span>' +
                chipsHtml +
            '</div>' +
            '<div class="cat-roster-add-row" data-add-url="' + escapeHtml(addUrl) + '" style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">' +
                '<input type="text" class="cat-roster-filter" placeholder="🔍 Filtrar ou novo atleta..." ' +
                'style="height:28px;padding:0 8px;border-radius:5px;border:1px solid rgba(148,163,184,.35);background:rgba(15,23,42,.8);color:inherit;font-size:12px;width:190px;">' +
                '<select class="cat-roster-select" style="height:28px;padding:0 8px;border-radius:5px;border:1px solid rgba(148,163,184,.35);background:rgba(15,23,42,.95);color:inherit;font-size:12px;min-width:200px;max-width:280px;"></select>' +
                '<button type="button" class="cat-roster-confirm-btn" style="cursor:pointer;height:28px;padding:0 10px;border-radius:5px;border:1px solid #22c55e;background:#16a34a;color:#fff;font-size:12px;font-weight:700;">+ Vincular</button>' +
                '<button type="button" class="cat-roster-create-btn" style="display:none;cursor:pointer;height:28px;padding:0 10px;border-radius:5px;border:1px solid #38bdf8;background:rgba(14,165,233,.25);color:#7dd3fc;font-size:12px;font-weight:700;">+ Criar e Vincular</button>' +
                '<span class="cat-roster-msg" style="font-size:11.5px;"></span>' +
            '</div>';

        var sel = panelEl.querySelector('.cat-roster-select');
        var crBtn = panelEl.querySelector('.cat-roster-create-btn');
        sel._loadedItems = data.available_players || [];
        renderSelectOptions(sel, sel._loadedItems, '', crBtn);

        // Atualiza texto de membros na linha principal da dupla/equipe
        var wrap = panelEl.closest('.cat-inscrito-wrap');
        if (wrap) {
            var txtEl = wrap.querySelector('.cat-team-members-text');
            if (txtEl) {
                if (data.is_empty) {
                    txtEl.style.color = '#fbbf24';
                    txtEl.style.opacity = '1';
                    txtEl.textContent = '⚠ Sem atletas vinculados';
                } else {
                    txtEl.style.color = '';
                    txtEl.style.opacity = '.78';
                    txtEl.textContent = '— ' + data.summary_text;
                }
            }
        }
    }

    // ── Helpers do Drawer inline de Partidas / Placar / Agendamento ──
    function renderMatchesDrawer(drawerBox, data, activeFilter, savedMatchId, savedNotice, savedLevel) {
        var matches = data.matches || [];
        var courts = data.courts || [];
        var isDirect = !!data.is_direct_score;
        var isKo = !!data.is_knockout;
        var setsToWin = data.sets_to_win || 2;
        var formatLabel = data.format_label || '';
        var filter = activeFilter || 'all';
        drawerBox._lastData = data;
        drawerBox._activeFilter = filter;

        var pendingCount = matches.filter(function(m) { return m.status !== 'completed'; }).length;
        var completedCount = matches.filter(function(m) { return m.status === 'completed'; }).length;

        var filtered = matches.filter(function(m) {
            if (filter === 'pending') return m.status !== 'completed';
            if (filter === 'completed') return m.status === 'completed';
            return true;
        });

        function pillStyle(isAct) {
            return 'cursor:pointer;padding:2px 9px;border-radius:999px;font-size:11px;font-weight:700;border:1px solid ' +
                (isAct ? 'rgba(16,185,129,.7);background:rgba(16,185,129,.25);color:#6ee7b7;' : 'rgba(148,163,184,.3);background:rgba(148,163,184,.1);color:#cbd5e1;');
        }

        var fmtBadge = formatLabel
            ? '<span style="padding:2px 9px;border-radius:999px;background:rgba(245,158,11,.18);border:1px solid rgba(245,158,11,.45);color:#fcd34d;font-size:11px;font-weight:700;white-space:nowrap;">📋 ' + escapeHtml(formatLabel) + '</span>'
            : '';

        var headerHtml =
            '<div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;' +
            'padding:7px 14px;background:rgba(16,185,129,.12);border-bottom:1px solid rgba(148,163,184,.2);">' +
                '<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">' +
                    '<span style="font-size:12px;font-weight:700;color:#6ee7b7;">🎾 Partidas — ' + escapeHtml(drawerBox.dataset.catLabel || '') + ' (' + matches.length + ')</span>' +
                    fmtBadge +
                '</div>' +
                '<div style="display:flex;align-items:center;gap:6px;">' +
                    '<button type="button" class="cat-mfilter-btn" data-filter="all" style="' + pillStyle(filter === 'all') + '">Todos (' + matches.length + ')</button>' +
                    '<button type="button" class="cat-mfilter-btn" data-filter="pending" style="' + pillStyle(filter === 'pending') + '">Pendentes (' + pendingCount + ')</button>' +
                    '<button type="button" class="cat-mfilter-btn" data-filter="completed" style="' + pillStyle(filter === 'completed') + '">Finalizados (' + completedCount + ')</button>' +
                '</div>' +
            '</div>';

        var bodyHtml = '';
        if (!filtered.length) {
            bodyHtml = '<div style="padding:12px 14px;font-size:12px;opacity:.7;">' +
                (matches.length ? 'Nenhuma partida neste filtro.' : 'Nenhuma partida gerada ainda para esta categoria. Use os botões no rodapé de CATEGORIAS para gerar chaves ou rodadas.') +
                '</div>';
        } else {
            var maxSetFields = setsToWin === 3 ? 5 : (setsToWin === 1 ? 1 : 3);
            filtered.forEach(function(m) {
                var phaseTxt = m.group_name ? ('G' + m.group_name + ' • ' + m.phase) : m.phase;
                var aStyle = 'font-size:12.5px;font-weight:' + (m.winner_side === 'a' ? '700;color:#4ade80;' : '600;');
                var bStyle = 'font-size:12.5px;font-weight:' + (m.winner_side === 'b' ? '700;color:#4ade80;' : '600;');
                var woVal = m.wo_a ? 'a' : (m.wo_b ? 'b' : '');
                var nameA = m.participant_a || 'Lado 1';
                var nameB = m.participant_b || 'Lado 2';

                var courtOpts = '<option value="">Quadra...</option>';
                courts.forEach(function(c) {
                    var sel = (String(m.court_id) === String(c.id)) ? ' selected' : '';
                    courtOpts += '<option value="' + c.id + '"' + sel + '>' + escapeHtml(c.name) + '</option>';
                });

                var scoreInputsHtml = '';
                var numInputStyle = 'width:42px;height:26px;text-align:center;border-radius:4px;border:1px solid rgba(148,163,184,.35);background:rgba(15,23,42,.85);color:inherit;font-size:12px;font-weight:700;padding:0 2px;';
                if (isDirect) {
                    scoreInputsHtml =
                        '<input type="number" min="0" class="cm-score-a" value="' + escapeHtml(m.score_a) + '" placeholder="-" title="Placar de ' + escapeHtml(nameA) + '" style="' + numInputStyle + '">' +
                        '<span style="opacity:.6;font-size:11px;">×</span>' +
                        '<input type="number" min="0" class="cm-score-b" value="' + escapeHtml(m.score_b) + '" placeholder="-" title="Placar de ' + escapeHtml(nameB) + '" style="' + numInputStyle + '">';
                    if (isKo || m.stage === 'knockout' || m.penalties_a !== '' || m.penalties_b !== '') {
                        scoreInputsHtml +=
                            '<span style="font-size:11px;opacity:.65;margin-left:4px;" title="Pênaltis">Pên:</span>' +
                            '<input type="number" min="0" class="cm-pen-a" value="' + escapeHtml(m.penalties_a) + '" placeholder="-" title="Pênaltis de ' + escapeHtml(nameA) + '" style="width:36px;height:26px;text-align:center;border-radius:4px;border:1px solid rgba(245,158,11,.35);background:rgba(15,23,42,.85);color:#fcd34d;font-size:11px;padding:0 2px;">' +
                            '<span style="opacity:.5;font-size:10px;">-</span>' +
                            '<input type="number" min="0" class="cm-pen-b" value="' + escapeHtml(m.penalties_b) + '" placeholder="-" title="Pênaltis de ' + escapeHtml(nameB) + '" style="width:36px;height:26px;text-align:center;border-radius:4px;border:1px solid rgba(245,158,11,.35);background:rgba(15,23,42,.85);color:#fcd34d;font-size:11px;padding:0 2px;">';
                    }
                } else {
                    var hasParciais = (m.set1_a !== '' || m.set1_b !== '' || m.set2_a !== '' || m.set2_b !== '');
                    scoreInputsHtml =
                        '<input type="number" min="0" max="5" class="cm-sets-a" value="' + escapeHtml(m.sets_a) + '" placeholder="S" title="Sets ganhos por ' + escapeHtml(nameA) + '" style="' + numInputStyle + '">' +
                        '<span style="opacity:.6;font-size:11px;">×</span>' +
                        '<input type="number" min="0" max="5" class="cm-sets-b" value="' + escapeHtml(m.sets_b) + '" placeholder="S" title="Sets ganhos por ' + escapeHtml(nameB) + '" style="' + numInputStyle + '">' +
                        '<button type="button" class="cm-toggle-parciais" title="Preencher games/pontos por set" style="cursor:pointer;height:26px;padding:0 6px;border-radius:4px;border:1px solid rgba(148,163,184,.3);background:' + (hasParciais ? 'rgba(59,130,246,.22)' : 'transparent') + ';color:#93c5fd;font-size:10.5px;">Parciais</button>';
                }

                var parciaisRow = '';
                if (!isDirect) {
                    var pInp = 'width:34px;height:24px;text-align:center;border-radius:4px;border:1px solid rgba(148,163,184,.3);background:rgba(15,23,42,.85);color:inherit;font-size:11px;padding:0 2px;';
                    var showParciais = (m.set1_a !== '' || m.set1_b !== '');
                    var setInputs = '';
                    for (var si = 1; si <= maxSetFields; si++) {
                        setInputs +=
                            '<span>S' + si + ': ' +
                            '<input type="number" min="0" class="cm-s' + si + 'a" value="' + escapeHtml(m['set' + si + '_a']) + '" title="Set ' + si + ' — ' + escapeHtml(nameA) + '" style="' + pInp + '">-' +
                            '<input type="number" min="0" class="cm-s' + si + 'b" value="' + escapeHtml(m['set' + si + '_b']) + '" title="Set ' + si + ' — ' + escapeHtml(nameB) + '" style="' + pInp + '">' +
                            '</span>';
                    }
                    parciaisRow =
                        '<div class="cm-parciais-box" style="display:' + (showParciais ? 'flex' : 'none') + ';align-items:center;gap:10px;flex-wrap:wrap;padding:5px 14px 7px 14px;background:rgba(15,23,42,.35);border-top:1px dashed rgba(148,163,184,.15);font-size:11px;">' +
                            '<span style="opacity:.75;">Parciais (<b>' + escapeHtml(nameA) + '</b> × <b>' + escapeHtml(nameB) + '</b>):</span>' +
                            setInputs +
                        '</div>';
                }

                var justSaved = (savedMatchId && String(savedMatchId) === String(m.id));
                var fbHtml = '';
                if (justSaved && savedNotice) {
                    var isWarn = (savedLevel === 'warning');
                    fbHtml = '<div style="width:100%;padding:5px 14px;font-size:11.5px;font-weight:700;background:' +
                        (isWarn ? 'rgba(245,158,11,.16);color:#fcd34d;border-top:1px solid rgba(245,158,11,.35);' : 'rgba(16,185,129,.15);color:#6ee7b7;border-top:1px solid rgba(16,185,129,.3);') +
                        '">' + escapeHtml(savedNotice) + '</div>';
                }

                var statusBadge = m.status === 'completed'
                    ? '<span style="padding:1px 6px;border-radius:4px;background:rgba(16,185,129,.2);color:#6ee7b7;font-size:10.5px;font-weight:700;white-space:nowrap;">✓ Fim</span>'
                    : '<span style="padding:1px 6px;border-radius:4px;background:rgba(148,163,184,.16);color:#cbd5e1;font-size:10.5px;white-space:nowrap;">Pendente</span>';

                bodyHtml +=
                    '<div class="cm-match-wrap" data-match-id="' + m.id + '" data-save-url="' + escapeHtml(m.save_url) + '" style="border-bottom:1px solid rgba(255,255,255,.07);">' +
                        '<div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;padding:7px 14px;width:100%;box-sizing:border-box;">' +
                            '<div style="display:flex;align-items:center;gap:8px;min-width:220px;flex:1;flex-wrap:wrap;">' +
                                '<span style="padding:2px 7px;border-radius:4px;background:rgba(59,130,246,.16);color:#93c5fd;font-size:11px;font-weight:600;white-space:nowrap;">' + escapeHtml(phaseTxt) + '</span>' +
                                statusBadge +
                                '<span style="' + aStyle + '">' + escapeHtml(nameA) + '</span>' +
                                '<span style="opacity:.5;font-size:11px;">vs</span>' +
                                '<span style="' + bStyle + '">' + escapeHtml(nameB) + '</span>' +
                            '</div>' +
                            '<div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;flex-shrink:0;">' +
                                scoreInputsHtml +
                                '<select class="cm-wo" title="W.O." style="height:26px;padding:0 5px;border-radius:4px;border:1px solid rgba(148,163,184,.3);background:rgba(15,23,42,.9);color:inherit;font-size:11px;max-width:170px;">' +
                                    '<option value=""' + (woVal === '' ? ' selected' : '') + '>Normal</option>' +
                                    '<option value="a"' + (woVal === 'a' ? ' selected' : '') + '>W.O. — ' + escapeHtml(nameA) + ' perdeu</option>' +
                                    '<option value="b"' + (woVal === 'b' ? ' selected' : '') + '>W.O. — ' + escapeHtml(nameB) + ' perdeu</option>' +
                                '</select>' +
                                '<select class="cm-court" title="Quadra / Campo" style="height:26px;padding:0 6px;border-radius:4px;border:1px solid rgba(148,163,184,.3);background:rgba(15,23,42,.9);color:inherit;font-size:11.5px;max-width:140px;">' + courtOpts + '</select>' +
                                '<input type="datetime-local" class="cm-datetime" value="' + escapeHtml(m.scheduled_local) + '" title="Data e hora" style="height:26px;padding:0 6px;border-radius:4px;border:1px solid rgba(148,163,184,.3);background:rgba(15,23,42,.9);color:inherit;font-size:11.5px;">' +
                                '<button type="button" class="cm-save-btn" style="cursor:pointer;height:26px;padding:0 10px;border-radius:5px;border:1px solid #3b82f6;background:#2563eb;color:#fff;font-size:11.5px;font-weight:700;white-space:nowrap;">💾 Salvar</button>' +
                                '<a href="' + escapeHtml(m.admin_url) + '" title="Abrir Súmula completa / detalhes da partida" style="display:inline-flex;align-items:center;height:26px;padding:0 7px;border-radius:5px;background:rgba(148,163,184,.14);border:1px solid rgba(148,163,184,.3);color:#cbd5e1;font-size:11.5px;text-decoration:none;">⚙</a>' +
                                '<span class="cm-save-feedback" style="font-size:11px;font-weight:700;color:#4ade80;"></span>' +
                            '</div>' +
                        '</div>' +
                        parciaisRow +
                        fbHtml +
                    '</div>';
            });
        }

        drawerBox.innerHTML = headerHtml + '<div>' + bodyHtml + '</div>';
    }

    function loadMatchesForCategory(drawerBox, filterOverride) {
        drawerBox.innerHTML = '<div style="padding:12px 14px;font-size:12px;opacity:.75;">Carregando partidas...</div>';
        fetch(drawerBox.dataset.matchesUrl, { credentials: 'same-origin' })
            .then(function(r) { return r.json(); })
            .then(function(data) {
                if (!data.ok) {
                    drawerBox.innerHTML = '<div style="padding:12px 14px;font-size:12px;color:#fca5a5;">' + escapeHtml(data.error || 'Erro ao carregar partidas.') + '</div>';
                    return;
                }
                renderMatchesDrawer(drawerBox, data, filterOverride || 'all', null);
            })
            .catch(function() {
                drawerBox.innerHTML = '<div style="padding:12px 14px;font-size:12px;color:#fca5a5;">Erro de conexão ao carregar partidas.</div>';
            });
    }

    // ── Delegação global de cliques para todas as ações inline ──
    document.addEventListener('click', function(e) {
        // A. Toggle do drawer de Partidas (🎾 X jogo(s) ▾)
        var mToggle = e.target.closest('.cat-matches-toggle');
        if (mToggle) {
            e.preventDefault();
            var tr = mToggle.closest('tr');
            if (!tr) return;

            closeSiblingDrawer(tr, 'cat-inscritos-drawer-row', '.cat-inscritos-toggle', '.cat-chev', 'rgba(148,163,184,.32)', 'rgba(148,163,184,.14)');

            var mChev = mToggle.querySelector('.cat-mchev');
            var existingM = findCategoryDrawer(tr, 'cat-matches-drawer-row');
            if (existingM) {
                var hidden = (existingM.style.display === 'none');
                existingM.style.display = hidden ? '' : 'none';
                if (mChev) mChev.textContent = hidden ? '▴' : '▾';
                mToggle.style.borderColor = hidden ? 'rgba(16,185,129,.75)' : 'rgba(16,185,129,.38)';
                mToggle.style.background = hidden ? 'rgba(16,185,129,.26)' : 'rgba(16,185,129,.14)';
                if (hidden) {
                    var bx = existingM.querySelector('.cat-matches-drawer-box');
                    if (bx) loadMatchesForCategory(bx, bx._activeFilter || 'all');
                }
                return;
            }

            var mTr = document.createElement('tr');
            mTr.className = 'cat-matches-drawer-row';
            var mTd = document.createElement('td');
            mTd.colSpan = Math.max(tr.cells.length, 10);
            mTd.style.cssText = 'padding: 2px 10px 14px 10px !important; border-top: none !important; background: transparent !important; text-align: left;';

            var box = document.createElement('div');
            box.className = 'cat-matches-drawer-box';
            box.dataset.catId = mToggle.dataset.catId;
            box.dataset.matchesUrl = mToggle.dataset.matchesUrl;
            box.dataset.catLabel = mToggle.dataset.catLabel || '';
            box.style.cssText = 'width:100%;box-sizing:border-box;border:1px solid rgba(16,185,129,.35);border-left:3px solid #10b981;border-radius:8px;background:rgba(15,23,42,.58);overflow:hidden;';
            mTd.appendChild(box);
            mTr.appendChild(mTd);

            tr.parentNode.insertBefore(mTr, tr.nextSibling);
            if (mChev) mChev.textContent = '▴';
            mToggle.style.borderColor = 'rgba(16,185,129,.75)';
            mToggle.style.background = 'rgba(16,185,129,.26)';
            loadMatchesForCategory(box, 'all');
            return;
        }

        // B. Filtros dentro do drawer de Partidas
        var mfBtn = e.target.closest('.cat-mfilter-btn');
        if (mfBtn) {
            e.preventDefault();
            var mBoxF = mfBtn.closest('.cat-matches-drawer-box');
            if (mBoxF && mBoxF._lastData) {
                renderMatchesDrawer(mBoxF, mBoxF._lastData, mfBtn.dataset.filter, null);
            }
            return;
        }

        // C. Toggle Parciais de Sets
        var parcBtn = e.target.closest('.cm-toggle-parciais');
        if (parcBtn) {
            e.preventDefault();
            var mWrapP = parcBtn.closest('.cm-match-wrap');
            var pBox = mWrapP ? mWrapP.querySelector('.cm-parciais-box') : null;
            if (pBox) {
                pBox.style.display = (pBox.style.display === 'none') ? 'flex' : 'none';
            }
            return;
        }

        // D. Salvar Partida inline (placar + quadra + data/hora)
        var saveMBtn = e.target.closest('.cm-save-btn');
        if (saveMBtn) {
            e.preventDefault();
            var mWrap = saveMBtn.closest('.cm-match-wrap');
            var mBoxS = saveMBtn.closest('.cat-matches-drawer-box');
            if (!mWrap || !mBoxS) return;

            var fdM = new FormData();
            var q = function(sel) { var el = mWrap.querySelector(sel); return el ? el.value : null; };
            var fields = [
                ['score_a', '.cm-score-a'], ['score_b', '.cm-score-b'],
                ['penalties_a', '.cm-pen-a'], ['penalties_b', '.cm-pen-b'],
                ['sets_a', '.cm-sets-a'], ['sets_b', '.cm-sets-b'],
                ['set1_a', '.cm-s1a'], ['set1_b', '.cm-s1b'],
                ['set2_a', '.cm-s2a'], ['set2_b', '.cm-s2b'],
                ['set3_a', '.cm-s3a'], ['set3_b', '.cm-s3b'],
                ['set4_a', '.cm-s4a'], ['set4_b', '.cm-s4b'],
                ['set5_a', '.cm-s5a'], ['set5_b', '.cm-s5b'],
                ['wo', '.cm-wo'], ['court_id', '.cm-court'], ['scheduled_local', '.cm-datetime']
            ];
            fields.forEach(function(pair) {
                var val = q(pair[1]);
                if (val !== null) fdM.append(pair[0], val);
            });

            var fb = mWrap.querySelector('.cm-save-feedback');
            saveMBtn.disabled = true;
            if (fb) { fb.style.color = '#93c5fd'; fb.textContent = 'Salvando...'; }

            fetch(mWrap.dataset.saveUrl, {
                method: 'POST',
                credentials: 'same-origin',
                headers: { 'X-CSRFToken': getCsrfToken() },
                body: fdM
            })
                .then(function(r) { return r.json(); })
                .then(function(data) {
                    if (!data.ok) {
                        saveMBtn.disabled = false;
                        if (fb) { fb.style.color = '#fca5a5'; fb.textContent = data.error || 'Erro'; }
                        return;
                    }
                    renderMatchesDrawer(mBoxS, data, mBoxS._activeFilter || 'all', data.saved_match_id, data.saved_notice, data.saved_notice_level);
                    var mtBtn = document.querySelector('.cat-matches-toggle[data-cat-id="' + mBoxS.dataset.catId + '"]');
                    if (mtBtn) {
                        var mc = mtBtn.querySelector('.cat-matches-count');
                        if (mc) mc.textContent = data.matches_count;
                    }
                    var footerM = document.getElementById('ac-stat-matches');
                    if (footerM && typeof data.tournament_matches_count === 'number') {
                        footerM.textContent = '🎾 ' + data.tournament_matches_count + ' jogo(s)';
                    }
                })
                .catch(function() {
                    saveMBtn.disabled = false;
                    if (fb) { fb.style.color = '#fca5a5'; fb.textContent = 'Erro de rede'; }
                });
            return;
        }

        // 1. Abrir formulário inline "+ Adicionar outro(a) Participante"
        var openBtn = e.target.closest('.cat-open-add-btn');
        if (openBtn) {
            e.preventDefault();
            var drawerBox = openBtn.closest('.cat-inscritos-drawer-box');
            if (!drawerBox) return;
            var formRow = drawerBox.querySelector('.cat-add-form');
            if (formRow) {
                var showing = formRow.style.display === 'flex';
                formRow.style.display = showing ? 'none' : 'flex';
                if (!showing) {
                    loadOptionsForDrawer(drawerBox, false);
                    var filterInp = formRow.querySelector('.cat-add-filter');
                    if (filterInp) filterInp.focus();
                }
            }
            return;
        }

        // 2. Cancelar adição inline
        var cancelBtn = e.target.closest('.cat-cancel-add-btn');
        if (cancelBtn) {
            e.preventDefault();
            var formRowC = cancelBtn.closest('.cat-add-form');
            if (formRowC) formRowC.style.display = 'none';
            return;
        }

        // 3. Confirmar adição de participante existente
        var confirmBtn = e.target.closest('.cat-confirm-add-btn');
        if (confirmBtn) {
            e.preventDefault();
            var drawerBoxA = confirmBtn.closest('.cat-inscritos-drawer-box');
            if (drawerBoxA) submitAddParticipant(drawerBoxA, false);
            return;
        }

        // 3b. Cadastrar novo participante na hora e inscrever
        var createNewBtn = e.target.closest('.cat-create-new-btn');
        if (createNewBtn) {
            e.preventDefault();
            var drawerBoxN = createNewBtn.closest('.cat-inscritos-drawer-box');
            if (drawerBoxN) submitAddParticipant(drawerBoxN, true);
            return;
        }

        // 4. Remover participante inline
        var remBtn = e.target.closest('.cat-remove-participant');
        if (remBtn) {
            e.preventDefault();
            var pname = remBtn.dataset.name || 'este participante';
            if (!confirm('Remover "' + pname + '" desta categoria?')) return;
            var drawerBoxR = remBtn.closest('.cat-inscritos-drawer-box');
            var wrapR = remBtn.closest('.cat-inscrito-wrap');
            remBtn.disabled = true;

            fetch(remBtn.dataset.removeUrl, {
                method: 'POST',
                credentials: 'same-origin',
                headers: { 'X-CSRFToken': getCsrfToken() }
            })
                .then(function(r) { return r.json(); })
                .then(function(data) {
                    if (!data.ok) {
                        remBtn.disabled = false;
                        alert(data.error || 'Não foi possível remover.');
                        return;
                    }
                    var listElR = drawerBoxR ? drawerBoxR.querySelector('.cat-inscritos-list') : null;
                    if (wrapR) wrapR.remove();
                    if (listElR) {
                        renumberRows(listElR);
                        if (!listElR.querySelector('.cat-inscrito-wrap')) {
                            listElR.innerHTML = '<div class="cat-empty-msg" style="padding:10px 14px;font-size:12px;opacity:.65;">Nenhum participante inscrito nesta categoria ainda.</div>';
                        }
                    }
                    if (drawerBoxR) {
                        updateCatCounts(drawerBoxR, data.cat_count, data.tournament_count);
                        var selR = drawerBoxR.querySelector('.cat-add-select');
                        if (selR) {
                            selR._loadedItems = null;
                            var formR = drawerBoxR.querySelector('.cat-add-form');
                            if (formR && formR.style.display === 'flex') {
                                loadOptionsForDrawer(drawerBoxR, true);
                            }
                        }
                    }
                })
                .catch(function() {
                    remBtn.disabled = false;
                    alert('Erro de conexão ao remover participante.');
                });
            return;
        }

        // 5. Toggle 1-clique Cabeça de Chave (★ CS)
        var seedBtn = e.target.closest('.cat-badge-seed');
        if (seedBtn) {
            e.preventDefault();
            var nextSeed = (seedBtn.dataset.isSeed === '1') ? '0' : '1';
            var fdS = new FormData();
            fdS.append('is_seed', nextSeed);
            fetch(seedBtn.dataset.editUrl, {
                method: 'POST',
                credentials: 'same-origin',
                headers: { 'X-CSRFToken': getCsrfToken() },
                body: fdS
            })
                .then(function(r) { return r.json(); })
                .then(function(data) {
                    if (!data.ok) return;
                    seedBtn.dataset.isSeed = data.is_seed ? '1' : '0';
                    seedBtn.textContent = data.is_seed ? (data.seed_number ? ('★ CS #' + data.seed_number) : '★ CS') : '☆ CS';
                    seedBtn.style.borderColor = data.is_seed ? 'rgba(245,158,11,.5)' : 'rgba(148,163,184,.25)';
                    seedBtn.style.background = data.is_seed ? 'rgba(245,158,11,.22)' : 'rgba(148,163,184,.08)';
                    seedBtn.style.color = data.is_seed ? '#fbbf24' : 'rgba(203,213,225,.6)';
                });
            return;
        }

        // 6. Toggle 1-clique Status de Pagamento (Confirmada ↔ Pendente)
        var payBtn = e.target.closest('.cat-badge-payment');
        if (payBtn) {
            e.preventDefault();
            var nextPay = (payBtn.dataset.status === 'approved') ? 'pending' : 'approved';
            var fdP = new FormData();
            fdP.append('payment_status', nextPay);
            fetch(payBtn.dataset.editUrl, {
                method: 'POST',
                credentials: 'same-origin',
                headers: { 'X-CSRFToken': getCsrfToken() },
                body: fdP
            })
                .then(function(r) { return r.json(); })
                .then(function(data) {
                    if (!data.ok) return;
                    var isApp = (data.payment_status === 'approved');
                    payBtn.dataset.status = data.payment_status;
                    payBtn.textContent = isApp ? '✓ Confirmada' : data.payment_status_display;
                    payBtn.style.borderColor = isApp ? 'rgba(16,185,129,.4)' : 'rgba(239,68,68,.45)';
                    payBtn.style.background = isApp ? 'rgba(16,185,129,.14)' : 'rgba(239,68,68,.18)';
                    payBtn.style.color = isApp ? '#6ee7b7' : '#fca5a5';
                    var footerStat = document.getElementById('ac-stat-participants');
                    if (footerStat && typeof data.tournament_count === 'number') {
                        footerStat.textContent = '👥 ' + data.tournament_count + ' inscrito(s)';
                    }
                });
            return;
        }

        // 7. Edição inline do Grupo (clique vira input rápido)
        var grpBtn = e.target.closest('.cat-badge-group');
        if (grpBtn) {
            e.preventDefault();
            var cur = grpBtn.dataset.group || '';
            var inp = document.createElement('input');
            inp.type = 'text';
            inp.value = cur;
            inp.placeholder = 'A, B...';
            inp.style.cssText = 'width:58px;height:22px;padding:0 6px;border-radius:4px;border:1px solid #6366f1;background:rgba(15,23,42,.95);color:#e2e8f0;font-size:11px;font-weight:700;text-transform:uppercase;';
            grpBtn.style.display = 'none';
            grpBtn.parentNode.insertBefore(inp, grpBtn.nextSibling);
            inp.focus();
            inp.select();

            var committed = false;
            function commitGroup() {
                if (committed) return;
                committed = true;
                var newVal = (inp.value || '').trim().toUpperCase();
                inp.remove();
                grpBtn.style.display = '';
                if (newVal === cur) return;
                var fdG = new FormData();
                fdG.append('group_name', newVal);
                fetch(grpBtn.dataset.editUrl, {
                    method: 'POST',
                    credentials: 'same-origin',
                    headers: { 'X-CSRFToken': getCsrfToken() },
                    body: fdG
                })
                    .then(function(r) { return r.json(); })
                    .then(function(data) {
                        if (!data.ok) return;
                        grpBtn.dataset.group = data.group_name;
                        grpBtn.textContent = data.group_name ? ('Grupo ' + data.group_name) : '+ Grupo';
                        grpBtn.style.borderColor = data.group_name ? 'rgba(99,102,241,.45)' : 'rgba(148,163,184,.25)';
                        grpBtn.style.background = data.group_name ? 'rgba(99,102,241,.22)' : 'rgba(148,163,184,.08)';
                        grpBtn.style.color = data.group_name ? '#a5b4fc' : 'rgba(203,213,225,.65)';
                    });
            }
            inp.addEventListener('blur', commitGroup);
            inp.addEventListener('keydown', function(ev) {
                if (ev.key === 'Enter') { ev.preventDefault(); commitGroup(); }
                if (ev.key === 'Escape') { committed = true; inp.remove(); grpBtn.style.display = ''; }
            });
            return;
        }

        // 8. Abrir / fechar Elenco inline de Dupla / Equipe (👥 Elenco)
        var rosterBtn = e.target.closest('.cat-team-roster-btn');
        if (rosterBtn) {
            e.preventDefault();
            var wrapT = rosterBtn.closest('.cat-inscrito-wrap');
            var panelT = wrapT ? wrapT.querySelector('.cat-team-roster-panel') : null;
            if (!panelT) return;
            var isOpen = panelT.style.display === 'block';
            if (isOpen) {
                panelT.style.display = 'none';
                return;
            }
            panelT.style.display = 'block';
            panelT.innerHTML = '<span style="font-size:12px;opacity:.7;">Carregando elenco...</span>';
            fetch(rosterBtn.dataset.rosterUrl, { credentials: 'same-origin' })
                .then(function(r) { return r.json(); })
                .then(function(data) {
                    if (!data.ok) {
                        panelT.innerHTML = '<span style="font-size:12px;color:#fca5a5;">' + escapeHtml(data.error || 'Erro') + '</span>';
                        return;
                    }
                    renderTeamRosterPanel(panelT, data, rosterBtn.dataset.rosterAddUrl);
                });
            return;
        }

        // 9. Vincular atleta existente OU criar e vincular no Elenco da Dupla/Equipe
        var rAddBtn = e.target.closest('.cat-roster-confirm-btn, .cat-roster-create-btn');
        if (rAddBtn) {
            e.preventDefault();
            var addRow = rAddBtn.closest('.cat-roster-add-row');
            var panelR = rAddBtn.closest('.cat-team-roster-panel');
            if (!addRow || !panelR) return;
            var isCreate = rAddBtn.classList.contains('cat-roster-create-btn');
            var selR = addRow.querySelector('.cat-roster-select');
            var filR = addRow.querySelector('.cat-roster-filter');
            var msgR = addRow.querySelector('.cat-roster-msg');
            var fdR = new FormData();
            if (isCreate) {
                var nName = rAddBtn.dataset.newName || (filR ? filR.value.trim() : '');
                if (!nName) return;
                fdR.append('new_player_name', nName);
            } else {
                if (!selR || !selR.value) {
                    if (msgR) { msgR.style.color = '#fbbf24'; msgR.textContent = 'Selecione um atleta.'; }
                    return;
                }
                fdR.append('player_id', selR.value);
            }
            rAddBtn.disabled = true;
            fetch(addRow.dataset.addUrl, {
                method: 'POST',
                credentials: 'same-origin',
                headers: { 'X-CSRFToken': getCsrfToken() },
                body: fdR
            })
                .then(function(r) { return r.json(); })
                .then(function(data) {
                    if (!data.ok) {
                        rAddBtn.disabled = false;
                        if (msgR) { msgR.style.color = '#fca5a5'; msgR.textContent = data.error || 'Erro'; }
                        return;
                    }
                    renderTeamRosterPanel(panelR, data, addRow.dataset.addUrl);
                });
            return;
        }

        // 10. Remover atleta do Elenco da Dupla/Equipe
        var rRemBtn = e.target.closest('.cat-roster-remove-btn');
        if (rRemBtn) {
            e.preventDefault();
            var panelRem = rRemBtn.closest('.cat-team-roster-panel');
            var addRowRem = panelRem ? panelRem.querySelector('.cat-roster-add-row') : null;
            var addUrlRem = addRowRem ? addRowRem.dataset.addUrl : '';
            rRemBtn.disabled = true;
            fetch(rRemBtn.dataset.removeUrl, {
                method: 'POST',
                credentials: 'same-origin',
                headers: { 'X-CSRFToken': getCsrfToken() }
            })
                .then(function(r) { return r.json(); })
                .then(function(data) {
                    if (data.ok && panelRem) {
                        renderTeamRosterPanel(panelRem, data, addUrlRem);
                    }
                });
        }
    });

    // ── Filtros de busca instantânea (Participantes e Elenco) ──
    document.addEventListener('input', function(e) {
        if (!e.target.classList) return;
        if (e.target.classList.contains('cat-add-filter')) {
            var drawerBox = e.target.closest('.cat-inscritos-drawer-box');
            if (!drawerBox) return;
            var selectEl = drawerBox.querySelector('.cat-add-select');
            var createBtn = drawerBox.querySelector('.cat-create-new-btn');
            if (selectEl && selectEl._loadedItems) {
                renderSelectOptions(selectEl, selectEl._loadedItems, e.target.value, createBtn);
            }
            return;
        }
        if (e.target.classList.contains('cat-roster-filter')) {
            var rowR = e.target.closest('.cat-roster-add-row');
            if (!rowR) return;
            var selR = rowR.querySelector('.cat-roster-select');
            var crR = rowR.querySelector('.cat-roster-create-btn');
            if (selR && selR._loadedItems) {
                renderSelectOptions(selR, selR._loadedItems, e.target.value, crR);
            }
        }
    });
});
