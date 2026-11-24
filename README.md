# Chamados Facilities | F A Oliva

Sistema de chamados de facilities (apoio de pé/monitor, serviços de escritório, manutenção predial,
ar condicionado, limpeza). Substitui o app do AppSheet + planilha.

- **Backend:** FastAPI + SQLAlchemy + MariaDB
- **Frontend:** `frontend/index.html` (arquivo único, lido a cada acesso: trocar o arquivo não exige restart)
- **Login:** usuário e senha da rede (AD `grupo.local`). Ninguém tem senha guardada no sistema.
- **E-mails:** Apps Script publicado como web app (`apps_script/Chamados_Email_Sistema.gs`), mesmo layout F A Oliva.
- **Produção:** FAO1APP01, `/opt/chamados-api`, porta **8040**, serviço `chamados.service`,
  domínio `facilities.faoliva.com.br` pelo Nginx Proxy Manager.

## Fluxo

```
Aguardando SST → Aguardando Gestor → Aguardando Gerência → Aguardando Manutenção → Em execução → Concluído
```

Cada categoria liga só as etapas que precisa (Admin → Categorias). A Gerência entra também quando o
**tipo** pede (Aquisição / Nova instalação).

| Categoria | Etapas | Executa |
|---|---|---|
| Apoio de pé | SST | SST |
| Apoio de monitor | SST | TI |
| Serviços de escritório | Gestor (+ Gerência se Aquisição) | Suprimentos |
| Manutenção predial | Gestor (+ Gerência se Nova instalação) → Manutenção aceita/recusa | Manutenção, ou SST com terceiro se recusar |
| Ar-condicionado | Gestor (+ Gerência se Aquisição) | SST (cópia sempre p/ sst@) |
| Limpeza e organização | — | SST |

- **Reprovar** (qualquer aprovador, motivo obrigatório) → Cancelado, solicitante recebe o motivo.
- **Manutenção** só aceita ou recusa. Recusou → Em execução com o SST (contrata terceiro por fora) e conclui.
- **Solicitante** pode cancelar o próprio chamado antes da execução, e avaliar (opcional) depois de concluído.
- **Gestor e gerente** são lidos do cadastro no servidor na hora da abertura e gravados no chamado.

## Quem vê o quê

| Tela | Quem |
|---|---|
| Meus chamados / Abrir chamado | Todos |
| Pendências | Quem tem algo para aprovar/executar |
| Painel / Todos | Quem tem alguma equipe (SST, TI, Suprimentos, Manutenção) ou é Admin |
| Administração | Admin e equipe SST (só Admin promove outro Admin) |

## Instalação no FAO1APP01

### 1. Código e venv
```bash
sudo mkdir -p /opt/chamados-api && sudo chown master:master /opt/chamados-api
cd /opt/chamados-api
git clone git@github.com:Urbitec/chamados-faoliva.git .     # ou copie a pasta
python3 -m venv venv
venv/bin/pip install -r requirements.txt
mkdir -p uploads backups
```

### 2. Banco
```bash
nano deploy/criar_banco.sql          # troque TROQUE_A_SENHA
sudo mariadb < deploy/criar_banco.sql
```
As tabelas e as categorias iniciais são criadas sozinhas na primeira subida.

### 3. `.env`
```bash
cp .env.example .env && nano .env
python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # SECRET_KEY
python3 -c "import secrets; print(secrets.token_urlsafe(32))"   # EMAIL_WEBAPP_TOKEN
```
- `LDAP_URL`: o mesmo controlador de domínio que o GLPI usa (Configurar → Autenticação → LDAP no GLPI).
- `LDAP_BIND_FORMAT`: `{usuario}@grupo.local`. Se o teste do passo 4 falhar com "usuário ou senha inválidos"
  usando a senha certa, tente `GRUPO\{usuario}` (nome NetBIOS do domínio).
- `LDAP_SYNC_USUARIO`/`SENHA`: conta de serviço do sync do GLPI (só para o botão "Sincronizar com o AD").

### 4. Testar o AD antes de subir
```bash
venv/bin/python -m app.cli testar-login seu.usuario
venv/bin/python -m app.cli admin seu.email@faoliva.com.br     # você vira Admin
```

### 5. Serviço
```bash
sudo cp deploy/chamados.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now chamados
curl http://localhost:8040/api/health        # {"ok":true}
journalctl -u chamados -f                    # logs
```

### 6. Nginx Proxy Manager
Proxy Host `facilities.faoliva.com.br` → `http://10.15.1.27:8040`, SSL Let's Encrypt, Force SSL.
Se a foto der erro de tamanho, em **Advanced** coloque `client_max_body_size 10m;`
(o app já reduz a foto no celular antes de enviar, normalmente fica abaixo de 1 MB).

### 7. Apps Script (e-mails)
1. Crie um projeto **novo** em script.google.com logado com `backup.google@faoliva.com.br`
   (nome sugerido: `Chamados_Email_Sistema`). Não use o projeto do AppSheet: as funções têm o mesmo nome.
2. Cole `apps_script/Chamados_Email_Sistema.gs`.
3. **Configurações do projeto → Propriedades do script:** `CHAMADOS_TOKEN` = o mesmo `EMAIL_WEBAPP_TOKEN` do `.env`.
4. Rode `testeEnvio` uma vez pelo editor (autoriza o Gmail e manda os 4 modelos para você).
5. **Implantar → Nova implantação → App da Web.** Executar como: *Eu*. Acesso: *Qualquer pessoa*.
6. Cole a URL `/exec` em `EMAIL_WEBAPP_URL` no `.env` e `sudo systemctl restart chamados`.

Abrindo a URL `/exec` no navegador deve aparecer `{"ok":true,...}`.
Falhas de envio aparecem em **Administração → Log de e-mails**, com botão de reenviar.

### 8. Usuários
- Cada pessoa entra sozinha no primeiro login (dados do AD: nome, e-mail, setor).
- Para trazer gestor/gerente/equipes que já estão na planilha: na planilha do AppSheet, aba **Usuarios** →
  Arquivo → Fazer download → CSV. Depois **Administração → Usuários → Importar CSV do AppSheet**.
- **Sincronizar com o AD** traz todos os ativos de uma vez e inativa quem saiu (sem apagar o histórico).
  Marque **Manter** em terceiros cadastrados à mão para não serem inativados.
- Sync automático diário (crontab do master):
  ```
  0 6 * * * cd /opt/chamados-api && venv/bin/python -m app.cli sync-ad >> sync-ad.log 2>&1
  ```

### 9. Backup
A senha do banco fica num arquivo só do `master` (não aparece no `crontab` nem no `ps`):
```bash
printf '[mysqldump]\nuser=chamados_app\npassword=SENHA_DO_BANCO\n' > ~/.my.cnf && chmod 600 ~/.my.cnf
```
```
30 23 * * * mysqldump chamados | gzip > /opt/chamados-api/backups/chamados_$(date +\%F).sql.gz
```
(e copie a pasta `uploads/` junto, é onde ficam as fotos).

## Atualizar
- **Só o frontend:** troque `frontend/index.html` (backup antes). Não precisa reiniciar.
- **Backend:** `git pull` (ou copie os arquivos) e `sudo systemctl restart chamados`.

## Testes (na sua máquina)
```bash
pip install -r requirements.txt pytest
python -m pytest -q
```
Rodar local sem AD: `AUTH_MODE=dev DATABASE_URL=sqlite:///./local.db COOKIE_SECURE=false uvicorn app.main:app --reload`
(no modo dev o login aceita qualquer e-mail sem senha — **nunca** usar em produção).

## Virada do AppSheet
1. Suba o sistema e importe os usuários (passo 8).
2. Teste com 2 ou 3 pessoas (um chamado de cada categoria).
3. Avise o pessoal do novo endereço e deixe o AppSheet só para terminar os chamados que já estão abertos.
4. Quando não houver mais chamado aberto no AppSheet: desligue os bots, o app e o workflow de sync do n8n.
