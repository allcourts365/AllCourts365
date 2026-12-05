# Plano de Implementação: Arquitetura Multiesportiva e Suporte a Esportes Coletivos no AllCourts365

> **Status:** Aprovado — Em Execução (`feature/esportes-coletivos`)  
> **Versão:** 1.1  
> **Data:** Dezembro de 2026  
> **Objetivo:** Expandir a plataforma AllCourts365 para atender modalidades esportivas coletivas (Futebol Society, Futsal, Basquete, Vôlei, Handebol, etc.) e em duplas, preservando 100% da integridade e compatibilidade dos rankings e torneios individuais já existentes (Tênis e Beach Tennis).

---

## 1. Visão Geral da Arquitetura

Atualmente, o AllCourts365 opera em torno do modelo `Player` (atleta individual). Em torneios de simples, cada partida opõe `player_a` contra `player_b`.

Para suportar esportes coletivos sem gambiarras, introduzimos a entidade **`Team` (Equipe/Time)**. O princípio chave é a **Generalização do Participante**.

---

## 2. Modificações no Banco de Dados (Modelos)

As alterações são aditivas (campos com `null=True, blank=True` ou defaults seguros), garantindo que nenhuma tabela ou dado existente de Tênis/Beach Tennis seja corrompido ou sofra parada.

- **Novos modelos:** `Team`, `TeamMember`, `MatchGoalScorer`.
- **Atualizações:** `Club`, `Department`, `Court`, `Tournament`, `CategoryPlayer`, `Match`.

---

## 3. Regras de Governança e Experiência de Uso

### 3.1. Painel do Atleta: Aba "Meus Times"
- O atleta visualiza os times aos quais pertence e seus elencos.
- Criação de equipe (quem cria vira Capitão), adição de atletas do clube e compartilhamento de link de convite via WhatsApp.

### 3.2. Fluxo de Inscrição em Torneios Coletivos
- Quando `competition_type` inclui `equipes`, apenas **Capitães** inscrevem sua equipe e selecionam o elenco do torneio.

### 3.3. Agendamento de Partidas, Lançamento de Resultados e Amistosos
- **Torneios Eliminatórios (Mata-Mata):** Por padrão, **somente os ADMs** administram o torneio, programação e lançamento de resultados (`allow_player_scheduling = False`, `allow_player_results = False`).
- **Torneios Sazonais Coletivos (Ranking / Liga):** Segue exatamente a regra dos esportes individuais — o ADM ativa ou desativa `allow_player_scheduling` e `allow_player_results` para liberar que os **Capitães** marquem jogos e lancem placares com aprovação mútua.
- **Seção de Amistosos entre Equipes:** O Capitão da Equipe A pode convidar a Equipe B para um amistoso. O Clube/Departamento pode ativar ou desativar o agendamento (`allow_friendly_scheduling`) e o lançamento de resultados (`allow_friendly_results`) pelos capitães, seguindo o mesmo fluxo de confirmação mútua dos torneios sazonais de tênis.

### 3.4. Motor de Chaveamento, Classificação e Súmula
- Mata-mata e ligas suportando `team_a`/`team_b`, escudos, placar direto (gols/pontos), prorrogação, pênaltis e tabela com J, V, E, D, GP, GC, SG, PTS.
- Súmula opcional de artilharia/pontuadores e página pública da equipe.
