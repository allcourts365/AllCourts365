document.addEventListener('DOMContentLoaded', function() {
    var teamA = document.getElementById('id_team_a');
    var teamB = document.getElementById('id_team_b');
    var playerA = document.getElementById('id_player_a');
    var playerB = document.getElementById('id_player_b');

    function selectedLabel(selectEl) {
        if (!selectEl || !selectEl.value) return '';
        var opt = selectEl.options[selectEl.selectedIndex];
        if (!opt) return '';
        // Remove trailing " (Clube ...)" from __str__ for cleaner label
        return opt.text.replace(/\s*\([^)]*\)\s*$/, '').trim();
    }

    function setFieldLabel(fieldId, newText) {
        var lbl = document.querySelector('label[for="' + fieldId + '"]');
        if (!lbl) return;
        // Preserve trailing colon if present in Django admin labels
        var hasColon = lbl.textContent.trim().endsWith(':');
        lbl.textContent = newText + (hasColon ? ':' : '');
    }

    function updateDynamicParticipantLabels() {
        var nameA = selectedLabel(teamA) || selectedLabel(playerA) || 'Participante A';
        var nameB = selectedLabel(teamB) || selectedLabel(playerB) || 'Participante B';

        setFieldLabel('id_score_a', 'Placar — ' + nameA);
        setFieldLabel('id_score_b', 'Placar — ' + nameB);
        setFieldLabel('id_penalties_a', 'Pênaltis — ' + nameA);
        setFieldLabel('id_penalties_b', 'Pênaltis — ' + nameB);
        setFieldLabel('id_sets_a', 'Sets Ganhos — ' + nameA);
        setFieldLabel('id_sets_b', 'Sets Ganhos — ' + nameB);
        setFieldLabel('id_wo_a', 'W.O. (' + nameA + ')');
        setFieldLabel('id_wo_b', 'W.O. (' + nameB + ')');

        for (var i = 1; i <= 5; i++) {
            setFieldLabel('id_set' + i + '_a', 'Set ' + i + ' — ' + nameA);
            setFieldLabel('id_set' + i + '_b', 'Set ' + i + ' — ' + nameB);
        }
    }

    [teamA, teamB, playerA, playerB].forEach(function(el) {
        if (el) {
            el.addEventListener('change', updateDynamicParticipantLabels);
        }
    });
});
