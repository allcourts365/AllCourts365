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

    // ── Drawer full-width para Inscritos de cada Categoria no CategoryInline ──
    document.addEventListener('click', function(e) {
        var btn = e.target.closest('.cat-inscritos-toggle');
        if (!btn) return;
        e.preventDefault();

        var tr = btn.closest('tr');
        if (!tr) return;

        var chev = btn.querySelector('.cat-chev');
        var next = tr.nextElementSibling;
        if (next && next.classList.contains('cat-inscritos-drawer-row')) {
            var isHidden = (next.style.display === 'none');
            next.style.display = isHidden ? '' : 'none';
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
});
