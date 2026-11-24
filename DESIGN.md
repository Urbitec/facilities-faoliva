# DESIGN.md — Chamados Facilities | F A Oliva

Sistema interno para qualquer funcionário pedir serviços de facilities e para aprovadores e executores tratarem
os pedidos. Usado pelo celular por quem abre e no computador por quem trata.

**Direção:** sistema corporativo sóbrio, da mesma família do SPFAO (menu escuro, vermelho F A Oliva, DM Sans),
com a tela de abertura no formato de catálogo do GLPI, que o pessoal já conhece.
Regra principal: **nada de enfeite**. Sem degradê, brilho, sombra colorida, rótulo em maiúsculas,
saudação ou separador "A · B". Estrutura e cor só quando carregam informação.

## Cor

| Token | Valor | Uso |
|---|---|---|
| `--red` | `#C8102E` | Botão principal, item ativo do menu, ícones do catálogo. Nunca para erro. |
| `--red-wash` | `#FDF2F4` | Fundo do card/linha do catálogo no hover |
| `--navy` | `#1B2A4A` | Títulos, números do resumo, aba selecionada |
| `--menu` | `#0F1923` | Menu lateral e barra do topo no celular |
| `--bg` / `--surface` | `#F5F6F8` / `#FFFFFF` | Fundo / cards |
| `--line` / `--line-soft` | `#D9DEE5` / `#E9ECF1` | Bordas / divisórias internas |
| `--text` / `--text-2` / `--muted` | `#1F2533` / `#4A5262` / `#667085` | Texto |

Status (sempre com texto): aguardando `#A15C07` em `#FFF7E8`; em execução `#1D4ED8` em `#EFF4FF`;
concluído `#15803D` em `#EDF8F1`; cancelado `#4A5262` em `#F1F3F6`; erro `#B42318` em `#FEF3F2`.

## Tipo

DM Sans 400/500/600/700, algarismos tabulares. Caixa normal em tudo.
Título 26/32 700 navy · subtítulo 15 · título de card 16/22 700 · corpo 14/21 · rótulo 13 600 · apoio 12–13.

## Forma

Superfícies planas com borda de 1px. Raio 6px (campos, botões) e 8px (cards). Sem sombra em repouso.
Foco: borda vermelha + anel `rgba(200,16,46,.15)`. Hover só muda borda/fundo, sem movimento.

## Telas

- **Menu lateral:** `#0F1923`, marca "F A Oliva" com quadrado vermelho de 10px (trocar pela logo oficial quando houver o arquivo),
  item ativo com fundo `#18273A` e barra vermelha de 3px.
- **Abrir chamado (tela inicial do usuário comum):** título, busca e grade de serviços (3/2/1 colunas).
  Card: ícone de linha vermelho 40px, nome, frase, exemplos e "Passa por …" quando não há tipos.
- **Tipos:** lista em card, agrupada em "Consertos e manutenção" e "Novas instalações/Compras (com aprovação da gerência)",
  como a lista de formulários do GLPI.
- **Listas de chamados:** tabela com cabeçalho cinza claro; no celular cada linha vira um bloco.
- **Painel:** resumo de 4 números num único card dividido, sem ícones.
- **Chamado:** protocolo + status no título; etapas como trilha de barras (verde feito, vermelho atual); dados e histórico em duas colunas.

## Ícones

Lucide, traço 2px (1,5px nos ícones grandes do catálogo), SVG inline. Sem emoji.
