# Plano de Implementação: Arquitetura Multiesportiva e Suporte a Esportes Coletivos no AllCourts365

> **Status:** Proposta Técnica Salva para Execução Futura  
> **Versão:** 1.0  
> **Data:** Novembro de 2026  
> **Objetivo:** Expandir a plataforma AllCourts365 para atender modalidades esportivas coletivas (Futebol Society, Futsal, Basquete, Vôlei, Handebol, etc.) e em duplas, preservando 100% da integridade e compatibilidade dos rankings e torneios individuais já existentes (Tênis e Beach Tennis).

---

## 1. Visão Geral da Arquitetura

Atualmente, o AllCourts365 opera em torno do modelo `Player` (atleta individual). Em torneios de simples, cada partida opõe `player_a` contra `player_b`.

Para suportar esportes coletivos sem gambiarras, introduzimos a entidade **`Team` (Equipe/Time)**. O princípio chave é a **Generalização do Participante**:

```mermaid
classDiagram
    direction TB
    class Club {
        +name: String
        +departments: Department[]
    }
    class Department {
        +name: String
        +sport_type: String
    }
    class Player {
        +user: User
        +name: String
        +club: Club
    }
    class Team {
        +name: String
        +club: Club
        +department: Department
        +captain: Player
        +logo: Image
        +members: Player[]
    }
    class Tournament {
        +name: String
        +competition_type: String (simples, duplas, team)
        +scoring_system: String (sets_games, sets_points, direct_score)
    }
    class Category {
        +name: String
        +tournament: Tournament
    }
    class CategoryEntry {
        +category: Category
        +player: Player (opcional se simples)
        +team: Team (opcional se coletivo/duplas)
        +points: Int
        +wins: Int
    }
    class Match {
        +category: Category
        +player_a: Player (legado)
        +player_b: Player (legado)
        +team_a: Team (novo)
        +team_b: Team (novo)
        +score_a: Int
        +score_b: Int
        +winner_team: Team
    }

    Club --> Department
    Club --> Player
    Club --> Team
    Player --> Team : captain / member
    Department --> Tournament
    Tournament --> Category
    Category --> CategoryEntry
    Category --> Match
    Team --> CategoryEntry
    Team --> Match
```

---

## 2. Modificações no Banco de Dados (Modelos)

As alterações são aditivas (campos com `null=True, blank=True`), garantindo que nenhuma tabela ou dado existente de Tênis/Beach Tennis seja corrompido ou sofra parada.

### 2.1. Novo Modelo: `Team` (`clubs/models.py`)
```python
class Team(models.Model):
    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name='teams', verbose_name="Clube")
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True, related_name='teams', verbose_name="Modalidade / Departamento")
    name = models.CharField(max_length=150, verbose_name="Nome da Equipe")
    logo = models.ImageField(upload_to='teams/logos/', null=True, blank=True, verbose_name="Escudo / Brasão")
    captain = models.ForeignKey('Player', on_delete=models.PROTECT, related_name='captained_teams', verbose_name="Capitão / Responsável")
    members = models.ManyToManyField('Player', through='TeamMember', related_name='teams', verbose_name="Elenco de Atletas")
    is_active = models.BooleanField(default=True, verbose_name="Equipe Ativa")
    created_at = models.DateTimeField(auto_now_add=True)
```

### 2.2. Novo Modelo: `TeamMember` (`clubs/models.py`)
```python
class TeamMember(models.Model):
    ROLE_CHOICES = [
        ('captain', 'Capitão'),
        ('player', 'Jogador Titular/Reserva'),
        ('staff', 'Comissão / Técnico'),
    ]
    team = models.ForeignKey(Team, on_delete=models.CASCADE)
    player = models.ForeignKey('Player', on_delete=models.CASCADE)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='player')
    jersey_number = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name="Número da Camisa")
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('team', 'player')
```

### 2.3. Atualização no Modelo `Tournament` (`clubs/models.py`)
Adicionar suporte a torneios coletivos e tipos de placar:
- **`competition_type`:** Estender as opções de `[('simples', 'Simples'), ('duplas', 'Duplas')]` para incluir:
  - `('equipes', 'Equipes / Coletivo')`
- **`scoring_system`:**
  - `('sets_games', 'Sets com Games (Tênis, Beach Tennis, Padel)')`
  - `('sets_points', 'Sets por Pontos (Vôlei, Futevôlei)')`
  - `('direct_score', 'Placar Direto / Gols / Pontos (Futebol, Futsal, Basquete, Handebol)')`
- **`team_min_players` / `team_max_players`:** Limites opcionais de tamanho de elenco por time.

### 2.4. Atualização nos Modelos `CategoryPlayer` e `Match`
- **`CategoryPlayer`:** Adicionar `team = models.ForeignKey(Team, null=True, blank=True, on_delete=models.CASCADE, related_name='category_entries')`. Se for torneio por equipe, a inscrição aponta para o `team`.
- **`Match`:**
  - `team_a = models.ForeignKey(Team, null=True, blank=True, related_name='matches_as_a', on_delete=models.SET_NULL)`
  - `team_b = models.ForeignKey(Team, null=True, blank=True, related_name='matches_as_b', on_delete=models.SET_NULL)`
  - `score_a = models.IntegerField(null=True, blank=True, verbose_name="Placar A (Gols/Pontos)")`
  - `score_b = models.IntegerField(null=True, blank=True, verbose_name="Placar B (Gols/Pontos)")`
  - `extra_time = models.BooleanField(default=False, verbose_name="Houve Prorrogação?")`
  - `penalties_a = models.IntegerField(null=True, blank=True, verbose_name="Pênaltis A")`
  - `penalties_b = models.IntegerField(null=True, blank=True, verbose_name="Pênaltis B")`
  - `winner_team = models.ForeignKey(Team, null=True, blank=True, related_name='won_matches', on_delete=models.SET_NULL)`

> [!NOTE]
> Em partidas de simples ou duplas já existentes, `player_a` e `player_b` continuam operando sem nenhuma alteração. Em partidas coletivas, `team_a` e `team_b` são utilizados. Uma property auxiliar `participant_a_name` e `participant_b_name` na classe `Match` normaliza a exibição em templates e brackets.

---

## 3. Experiência de Uso (UX & Funcionalidades)

### 3.1. Painel do Atleta: Aba "Meus Times"
- O atleta pode visualizar os times aos quais pertence e seus respectivos elencos.
- Botão **"Criar Nova Equipe"**: O atleta define nome, escudo e departamento. Ele automaticamente se torna o **Capitão**.
- **Gestão de Convites/Elenco:** O capitão pode convidar outros atletas do clube (pesquisa por nome/email ou compartilhamento de link de convite exclusivo do time via WhatsApp).

### 3.2. Fluxo de Inscrição em Torneios Coletivos
- Ao abrir as inscrições para um torneio de `competition_type = 'equipes'`:
  - Apenas **Capitães** de times elegíveis conseguem submeter a inscrição da equipe.
  - O capitão seleciona quais atletas do elenco farão parte da lista do torneio.
  - A taxa de inscrição pode ser cobrada por time ou calculada por atleta cadastrado.

### 3.3. Agendamento de Partidas e Lançamento de Resultados
- **Quem combina a data/quadra/campo:** Os capitães das duas equipes envolvidas (`team_a.captain` e `team_b.captain`).
- **Quem valida o resultado:**
  - O capitão da Equipe A lança o resultado (ex: `Boleiros FC 4 x 2 Galácticos`).
  - O capitão da Equipe B recebe a notificação no painel para confirmar ou contestar.
  - O administrador do clube pode intervir ou lançar diretamente pela mesa da organização.

### 3.4. Motor de Chaveamento e Classificação
- **Mata-Mata (Brackets):** O algoritmo de geração de chaves (`services.py`) chaveia as equipes inscritas no mesmo formato visual SVG/HTML responsivo, exibindo nome e escudo do time.
- **Tabela de Classificação de Campeonatos / Rankings:**
  - Colunas universais para esportes coletivos: **Jogos (J), Vitórias (V), Empates (E), Derrotas (D), Gols/Pontos Pró (GP), Gols/Pontos Contra (GC), Saldo (SG) e Pontos (PTS)**.

---

## 4. Cronograma de Execução em 4 Fases

```mermaid
flowchart LR
    F1["Fase 1: Modelos e Gestão de Times"] --> F2["Fase 2: Inscrições e Chaveamento Coletivo"]
    F2 --> F3["Fase 3: Motor de Placar e Súmula"]
    F3 --> F4["Fase 4: Estatísticas e Refinamento"]
```

### Fase 1: Fundação de Dados e Painel de Equipes
- [ ] Criar modelos `Team` e `TeamMember` em `clubs/models.py`.
- [ ] Adicionar campos de esporte e sistema de placar em `Tournament`.
- [ ] Gerar migração segura com Django (`python manage.py makemigrations clubs`).
- [ ] Criar views e templates para o Capitão criar e gerenciar seu time no Painel do Atleta.
- [ ] Registrar `Team` e `TeamMember` no Django Admin com filtros por clube.

### Fase 2: Inscrições e Chaveamento Coletivo
- [ ] Atualizar formulário e wizard de inscrição para permitir seleção de time quando o torneio for coletivo.
- [ ] Adaptar o gerador de confrontos em `clubs/services.py` para popular `team_a` e `team_b`.
- [ ] Ajustar `knockout_bracket.html` e `ranking_detail.html` para renderizar nome e escudo do time.

### Fase 3: Motor de Placares e Validação pelo Capitão
- [ ] Criar modal de lançamento de placar com suporte a:
  - Gols/Pontos diretos (`score_a` x `score_b`).
  - Prorrogação e Pênaltis.
  - Sets de vôlei (se modalidade for vôlei).
- [ ] Fluxo de aprovação mútua entre capitães.

### Fase 4: Súmula, Artilharia e Estatísticas
- [ ] Registro simplificado de artilharia / pontuadores da partida (opcional na súmula pós-jogo).
- [ ] Página pública do time com histórico de partidas, elenco e troféus conquistados.

---

## 5. Estratégia de Testes e Validação

1. **Teste de Regressão em Simples/Duplas:** Garantir que torneios de Tênis em andamento continuem funcionando sem alteração de comportamento.
2. **Teste de Torneio Coletivo (Futebol/Futsal):**
   - Criar 4 times com 6 atletas cada.
   - Gerar chave eliminatória semifinal + final.
   - Lançar placar direto com pênaltis (ex: 2x2, pênaltis 4x3).
   - Validar avanço do time vencedor para a final.
3. **Teste de Permissões:** Garantir que apenas atletas vinculados ao time vejam os jogos no calendário e que apenas o capitão possa aceitar horários ou enviar placares.
