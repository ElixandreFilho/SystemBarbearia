# Sistema Barbearia

Sistema web de agendamento para uma barbearia, conforme `BARBEARIA_SYSTEM_SPEC.md`.

## Desenvolvimento local

### Backend e banco

Copie `.env.example` para `.env` e ajuste os valores. Depois:

```bash
docker compose up --build
docker compose exec api alembic upgrade head
```

O PostgreSQL só aceita conexões desta máquina (`127.0.0.1:5434`; mude com `DB_PORT` no `.env`).

API: <http://localhost:8010>
Documentação: <http://localhost:8010/docs>

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Frontend: <http://localhost:5180>

### Barbearias e administradores

Cada barbearia tem o próprio link (`http://localhost:5180/<barbearia>`) e só enxerga os próprios dados.
A migração cria a primeira. Para criar o administrador dela ou outra barbearia já com o administrador:

```bash
docker compose exec -e PYTHONPATH=. api python scripts/create_admin.py --name "Nome" --email nome@exemplo.com --password "senha"
docker compose exec -e PYTHONPATH=. api python scripts/create_admin.py --new-shop "Navalha de Ouro" --name "Nome" --email nome@exemplo.com --password "senha"
```

### Dono do sistema

Quem administra o sistema entra em `http://localhost:5180/sistema`, com um login próprio, fora das barbearias.
Ali cria barbearias (com teste grátis de 14 dias e senha provisória do barbeiro), define preço e vencimento,
suspende e reativa. O comando cria o login ou troca a senha dele, que é pedida na hora e não aparece na tela:

```bash
docker compose exec -e PYTHONPATH=. api python scripts/create_owner.py --name "Nome" --email nome@exemplo.com
```

#### Testar no celular

Com o celular na mesma rede Wi-Fi, troque `192.168.0.10` pelo IP do computador:

1. Em `docker-compose.yml`, acrescente `http://192.168.0.10:5180` a `FRONTEND_ORIGINS` e recrie a API.
2. Crie `frontend/.env.local` com `VITE_API_BASE_URL=http://192.168.0.10:8010/api/v1`.
3. Rode `npm run dev:lan` e abra `http://192.168.0.10:5180` no celular.

## Testes e verificações

```bash
# Backend (dentro de backend/, com `pip install -e ".[dev]"`)
pytest

# Frontend (dentro de frontend/)
npm run build   # confere os tipos e gera a versão de produção
```

Os testes de integração precisam de um PostgreSQL descartável, porque **apagam todas as tabelas**.
O nome do banco deve conter `test`. Sem a variável, só os testes unitários rodam.

```bash
docker run -d --rm --name barbearia-test-db -e POSTGRES_USER=test -e POSTGRES_PASSWORD=test \
  -e POSTGRES_DB=barbearia_test -p 127.0.0.1:55432:5432 postgres:16-alpine
TEST_DATABASE_URL=postgresql+asyncpg://test:test@127.0.0.1:55432/barbearia_test pytest
```

No PowerShell, defina a variável antes: `$env:TEST_DATABASE_URL = "..."`.

## Produção

- `ENVIRONMENT=production` e `JWT_SECRET_KEY` com pelo menos 32 caracteres; sem isso a API não inicia.
- `DATABASE_URL` aceita o endereço do provedor como ele vem (`postgresql://...?sslmode=require`). Com
  `sslmode=verify-full`, a API também confere o certificado do banco; é o recomendado no Neon.
- Telas e API precisam estar no mesmo endereço, com HTTPS: o cookie de sessão não funciona de outro jeito.
  No Cloudflare Pages, `frontend/functions/api` repassa `/api` para a API. Defina lá `API_ORIGIN` (endereço
  da API) e `PROXY_SECRET`; a pasta raiz é `frontend`, o comando é `npm run build` e a saída é `dist`.
- `PROXY_SECRET`, igual nos dois lados e com pelo menos 32 caracteres, faz a API recusar quem não passa pelo
  site e confiar no IP informado por ele. Sem isso, todos dividiriam o mesmo limite de tentativas de login.
- `APP_BASE_URL` é o endereço público, usado no link do e-mail de recuperação de senha.
- O limite de tentativas fica na memória: rode uma única instância da API.
- Aplique `alembic upgrade head` antes de publicar uma versão nova.
- Não use `/health` para vigiar a API a cada minuto: ela consulta o banco e não o deixa dormir.
- `/docs` fica disponível só em desenvolvimento.

### Backup

`.github/workflows/backup.yml` copia o banco todo dia às 4h17, restaura a cópia em um banco vazio para provar
que ela serve, criptografa e guarda por 30 dias. Em repositório público ele se recusa a rodar.

1. Em *Settings > Secrets and variables > Actions*, crie os segredos `DATABASE_URL` e `BACKUP_PASSPHRASE`
   (20 caracteres ou mais) e a variável `BACKUP_ENABLED` com o valor `true`.
2. Guarde a `BACKUP_PASSPHRASE` também fora do GitHub: **sem ela, nenhum backup pode ser aberto**.
3. Em *Actions > Backup do banco*, rode uma vez para conferir.

O banco precisa ser PostgreSQL 18 ou anterior; para um mais novo, mude `POSTGRES_IMAGE`. Para restaurar, baixe
o arquivo da execução e aponte para um banco vazio:

```bash
DATABASE_URL="postgresql://..." BACKUP_PASSPHRASE="..." bash scripts/restore.sh barbearia-2027-01-01-0717.dump.gpg
```

## Regras da agenda

- Um atendimento por vez.
- A pausa para o almoço é a mesma todos os dias e se configura em Horários (padrão: 12h às 14h). Dá para desligá-la.
- O cliente agenda até o limite de dias configurado; o administrador pode agendar além dele.
- A duração vem da soma dos serviços. O administrador pode mudá-la em um atendimento, sem alterar o serviço.
- Se o tempo livre não comporta todos os serviços escolhidos, o cliente marca só os que cabem; os demais vão
  para as observações, para combinar com o barbeiro.

## Estrutura

- `backend/`: API FastAPI, migrations Alembic e testes.
- `frontend/`: aplicação Vue 3 + TypeScript + Vuetify.
- `docker-compose.yml`: PostgreSQL local e API.
- `BARBEARIA_SYSTEM_SPEC.md`: fonte de verdade do produto.
