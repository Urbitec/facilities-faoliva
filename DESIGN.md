# DESIGN.md — Chamados Facilities | FA Oliva

Sistema interno para qualquer funcionário pedir serviços de facilities (manutenção, ar condicionado,
mobília, limpeza, ergonomia) e para aprovadores e executores tratarem esses pedidos.
Quem usa: o funcionário comum, muitas vezes pelo celular, poucas vezes por mês; e SST, Manutenção,
Suprimentos, TI, gestores e gerentes, no computador, todo dia.
Sensação desejada: **simples como um catálogo de serviços** para quem abre, e **organizado como o SPFAO**
para quem trata. Mesma família visual do SPFAO, para os sistemas da F A Oliva parecerem um produto só.

> A direção vem do SPFAO (tokens, DM Sans, menu lateral escuro) e da tela de abertura do GLPI que o
> pessoal já conhece (catálogo de cards com ícone, descrição e exemplos). Não foi comparada com sites externos.

## Cor (iguais ao SPFAO)

| Token | Valor | Papel |
|---|---|---|
| `--primary` | `#C8102E` | Marca e ação principal. Branco sobre ele 5,9:1. Nunca para erro. |
| `--primary-dark` | `#A50D26` | Hover do primário |
| `--primary-tint` | `#FCEBEE` | Item ativo do menu, fundo dos ícones do catálogo |
| `--accent` | `#1B2A4A` | Azul-marinho estrutural: avatar, linha do tempo, números |
| `--accent-soft` | `#E9EDF5` | Fundos neutros de ícone e etiqueta |
| `--text` | `#1F2533` | Texto principal |
| `--text-secondary` | `#4F5666` | Rótulos |
| `--text-muted` | `#686F7D` | Apoio (5,0:1 no branco) |
| `--border` | `#E3E6EC` | Bordas |
| `--bg` | `#F4F5F7` | Fundo |
| `--bg-card` | `#FFFFFF` | Cards |

**Status do chamado** (sempre com texto):

| Status | Texto | Fundo | Borda |
|---|---|---|---|
| Aguardando (SST/Gestor/Gerência/Manutenção) | `#B45309` | `#FFFBEB` | `#FDE68A` |
| Em execução | `#1D4ED8` | `#EFF6FF` | `#BFDBFE` |
| Concluído | `#15803D` | `#ECFDF3` | `#ABEFC6` |
| Cancelado | `#4F5666` | `#F1F3F6` | `#E3E6EC` |
| Erro (formulário, falha de e-mail) | `#B42318` | `#FEF3F2` | `#FECDCA` |

Vermelho de marca ≠ vermelho de erro. Reprovar/Recusar são botões secundários com texto `#B42318`.

## Tipografia

**DM Sans** 400/500/600/700, algarismos tabulares.

| Uso | Tamanho / linha | Peso |
|---|---|---|
| Título da página | 24px / 30px | 700 |
| Título de card do catálogo | 16px / 22px | 700 |
| Título de card comum | 15px / 22px | 700 |
| Corpo, campo, tabela | 14px / 20px | 400–500 |
| Rótulo de campo | 13px / 18px | 600 |
| Etiqueta, cabeçalho de tabela, seção do menu | 11–12px / 16px | 600 |

## Espaço, forma, sombra

- Escala de 4px: 4, 8, 12, 16, 20, 24, 32, 40. Respiro da página 32px (desktop) / 16px (celular).
- Raio: 12px cards e modais, 8px campos e botões, 999px etiquetas.
- Sombra: `0 1px 2px rgba(16,24,40,.05)` em repouso; cards clicáveis sobem para
  `0 8px 24px rgba(16,24,40,.08)` com borda `--primary` no hover/foco.
- Foco: anel `0 0 0 3px rgba(200,16,46,.14)` + borda primária; `:focus-visible` com contorno de 2px.

## Componentes

- **Menu lateral (desktop ≥ 1024px):** escuro `#0F1923` (como o SPFAO original), 248px, logo vermelho no topo,
  itens com ícone de linha 18px em `#C3CCD8`; ativo com degradê vermelho translúcido, texto branco e barra
  vermelha de 4px. Rodapé `#142131` com avatar vermelho, nome e "Sair". No celular vira gaveta, e a barra do topo também fica escura.
- **Cabeçalho de destaque (hero):** catálogo, tipos e chamado. Degradê `--accent` → `#0F1923` com brilho vermelho
  radial nos cantos, título branco 30px, sobretítulo em `#FFB3BD` maiúsculo, busca branca com sombra.
- **Catálogo (tela inicial do usuário comum):** cards grandes em grade (1 col celular, 2 tablet, 3 desktop):
  ícone branco 56px em quadrado vermelho sólido com sombra (como os ícones do GLPI), título em `--accent`, título, descrição de uma linha e "Ex.: …" em `--text-muted`.
  Clicar abre o segundo nível (tipos) no mesmo formato, e depois o formulário. Busca no topo.
- **Botões:** primário vermelho; secundário branco com borda; perigo secundário com texto de erro;
  aprovar/aceitar/concluir em verde de status. Altura 40px (44px no celular).
- **Lista de chamados:** cards com protocolo, etiqueta de status, categoria › tipo e linha de apoio.
- **Detalhe:** linha do tempo das etapas, ações em destaque, dados em tabela, histórico.
- **Modal:** folha de baixo no celular, centrado no desktop.

## Ícones

Lucide (traço 2px), SVG inline. Sem emoji.
