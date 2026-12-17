# Conecta

Aplicação web de contabilidade em desenvolvimento, construída com Django e PostgreSQL. Este repositório contém a base de autenticação, os níveis iniciais de usuário e a infraestrutura para evoluir o sistema com migrações versionadas.

## Requisitos

- Python 3.11 ou superior
- Git
- PostgreSQL 16 ou superior

## Instalação no Windows

Clone o repositório e entre na pasta do projeto:

```powershell
git clone <URL-DO-REPOSITORIO>
Set-Location one-tech
```

Crie o ambiente Python, instale as dependências e crie sua configuração local:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Conecte-se ao PostgreSQL pelo HeidiSQL com uma conta administrativa local e crie o usuário de desenvolvimento e o banco. O usuário abaixo tem privilégios de superusuário **somente para desenvolvimento local**:

```sql
CREATE ROLE vinicius WITH LOGIN SUPERUSER CREATEDB CREATEROLE PASSWORD 'defina-uma-senha-local';
```

Crie o banco como proprietário desse usuário:

```sql
CREATE DATABASE onetech OWNER vinicius;
```

Edite `.env` com os dados do PostgreSQL instalado. Exemplo local:

```dotenv
DJANGO_SECRET_KEY=gere-uma-chave-secreta-para-este-ambiente
DJANGO_DEBUG=True
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1

DB_ENGINE=postgresql
DB_NAME=onetech
DB_USER=vinicius
DB_PASSWORD=sua-senha-local-do-postgresql
DB_HOST=127.0.0.1
DB_PORT=5432
```

Depois, aplique as migrações e execute o seeder dos dados iniciais:

```powershell
python manage.py migrate
python manage.py seed_initial_data --superuser-password 12345
python manage.py runserver
```

Abra <http://127.0.0.1:8000/>. Acesso local inicial:

- Usuário: `vinicius`
- Senha: `12345`
- Nível: Super Admin

Essa senha é apenas para o primeiro acesso local. Troque-a por uma senha forte antes de disponibilizar o sistema a outras pessoas ou publicar qualquer ambiente. O seeder é idempotente: cria os status que estiverem faltando e cria o Super Admin apenas se o usuário ainda não existir; não redefine nomes de status nem senhas existentes.

## Estilos da interface

A interface usa Tailwind CSS 4.3.5 e componentes compartilhados. Edite `core/styles/app.css` e os templates; não edite diretamente `core/static/core/css/app.css`, que é o arquivo compilado e versionado usado pela aplicação. Para atualizar o CSS, instale o [Tailwind CLI standalone 4.3.5](https://github.com/tailwindlabs/tailwindcss/releases/tag/v4.3.5) e execute na raiz do projeto:

```powershell
tailwindcss -i .\core\styles\app.css -o .\core\static\core\css\app.css --minify
```

Inclua o arquivo compilado no commit. O deploy não precisa instalar Node.js nem acessar um CDN. O reset global do Tailwind não é carregado para preservar a aparência e o comportamento dos formulários existentes. Prefira os componentes e as cores compartilhadas; os estilos específicos restantes foram mantidos para preservar o layout. O compilador procura classes nos templates, formulários e scripts do `core`; escreva os nomes completos das classes em vez de montá-los dinamicamente.

## Banco de dados e migrações

PostgreSQL é o banco padrão da aplicação. Os dados de conexão vêm de variáveis no `.env`, que não é versionado. SQLite continua disponível apenas quando configurado explicitamente com `DB_ENGINE=sqlite`; não é o banco principal do sistema.

Regra do projeto: todos os modelos próprios do Conecta devem usar UUID como chave primária, sem IDs sequenciais sempre que o banco suportar, exceto o ID numérico sequencial do log do sistema, mantido por decisão de produto. As tabelas internas gerenciadas pelo Django permanecem sob os padrões do framework. Essa convenção também está registrada em `AGENTS.md`. As alterações do esquema devem ser feitas nos modelos e registradas como migrações. A cadeia inicial foi organizada por domínio: `0001_initial` cria o usuário customizado e o catálogo de status exigido por ele, `0002_company` cria empresas e o vínculo do usuário, e `0003_system_logs` cria a auditoria. Para gerar uma nova migração após alterar modelos:

```powershell
python manage.py makemigrations
```

Revise e versione os arquivos incrementais criados em `core/migrations/`; não altere migrations já compartilhadas. Os registros iniciais são dados de seed, não parte do esquema: os status são semeados idempotentemente após `migrate`, e `seed_initial_data` também cria o Super Admin inicial com a senha informada. Para aplicar as migrações em qualquer máquina ou ambiente:

```powershell
python manage.py migrate
```

Para inspecionar as migrações aplicadas:

```powershell
python manage.py showmigrations
```

## Atualizando em outra máquina

Configure o PostgreSQL, crie o banco `onetech` vazio e prepare o `.env` local conforme acima. Depois de obter as alterações do repositório:

```powershell
git pull
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py seed_initial_data --superuser-password <senha-inicial>
```

As migrações versionadas criam e atualizam as tabelas preservando os dados existentes. O seeder não altera contas ou nomes de status existentes. Não apague o banco para atualizar o sistema. O comando `bootstrap_user` continua disponível para provisionar contas adicionais por linha de comando.

## Executar testes e verificações

```powershell
python manage.py test
python manage.py check
python manage.py makemigrations --check --dry-run
```

## Publicar em um VPS com Docker

A aplicação pode ser publicada em um VPS Ubuntu usando Docker Compose, PostgreSQL, Gunicorn e Caddy. Caddy termina o HTTPS; o banco não publica uma porta na internet, e arquivos enviados e dados do PostgreSQL ficam em volumes persistentes.

1. Instale Docker Engine e o plugin Docker Compose no VPS. Clone o repositório e entre na pasta do projeto.
2. Crie `.env.production` a partir de `.env.production.example`. Use o hostname do VPS (por exemplo, o hostname `*.hstgr.cloud` fornecido pela Hostinger), não um IP. Substitua `DJANGO_SECRET_KEY`, `DB_PASSWORD` e `DB_ADMIN_PASSWORD` por valores longos, únicos e aleatórios. Configure `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS` e `SITE_ADDRESS` com esse hostname. Mantenha esse arquivo privado; ele é ignorado pelo Git. Na primeira inicialização, o PostgreSQL cria um usuário de aplicação separado, sem privilégios de superusuário.
3. Libere as portas TCP 80 e 443 no firewall do VPS e confirme que o hostname aponta para o endereço do servidor.
4. Construa as imagens, aplique as migrações e gere os arquivos estáticos:

   ```sh
   docker compose --env-file .env.production build
   docker compose --env-file .env.production run --rm web python manage.py migrate --noinput
   docker compose --env-file .env.production run --rm web python manage.py collectstatic --noinput
   ```

5. Crie o Super Admin inicial com senha digitada de forma interativa e inicie os serviços:

   ```sh
   docker compose --env-file .env.production run --rm -it web python manage.py seed_initial_data
   docker compose --env-file .env.production up -d
   ```

6. Acesse `https://<hostname-do-vps>/`. O Caddy tentará obter um certificado TLS automaticamente. O primeiro cadastro pode levar alguns instantes; confirme no DNS e no firewall se o certificado não for emitido.

Para publicar uma atualização, obtenha o código novo, reconstrua as imagens, aplique `migrate` e `collectstatic` antes de recriar os serviços. Faça backup do volume `postgres_data` e do volume `media_data`; os volumes do Docker não substituem backups. Não use a senha inicial local `12345` em produção.

### Atualização automática no VPS

O timer `onetech-deploy.timer` verifica a branch `main` aproximadamente a cada minuto. Cada revisão nova é baixada em uma pasta própria, construída e submetida aos testes em SQLite isolado. Antes das migrações, o processo salva cópias do PostgreSQL e dos arquivos enviados em `/var/backups/onetech`; depois atualiza o serviço web e verifica a página de login e o CSS por HTTPS.

Uma atualização pode causar breve interrupção. Se falhar, consulte `journalctl -u onetech-deploy.service`; a mesma revisão não será tentada novamente até investigação e remoção do arquivo `/opt/onetech-auto/failed`, ou até chegar uma nova revisão. Migrações não são revertidas automaticamente. As cópias locais não substituem backups externos nem garantem uma restauração consistente se arquivos e dados forem alterados durante a cópia. Monitore o espaço em disco e configure backups externos e testes de restauração.

Esse processo atualiza a aplicação web, não o banco, Caddy, unidades systemd ou regras de firewall; alterações nesses componentes exigem revisão e aplicação manual. O script de atualização é substituído após cada publicação bem-sucedida. Quem pode enviar alterações para `main` pode executá-las no VPS; restrinja e proteja essa branch.

## Estrutura e arquitetura

```text
core/
  models/                                Models separados por entidade
    user.py                              Usuário, níveis e autenticação
    company.py                           Cadastro de empresas
    status.py                            Catálogo compartilhado de status
    system_log.py                        Auditoria do sistema
    files.py                             Validação e caminhos privados de arquivos
  forms/                                 Formulários separados por funcionalidade
    auth.py                              Formulários de autenticação
    users.py                             Perfil e gestão de usuários
    companies.py                         Cadastro e filtros de empresas
    statuses.py                          Cadastro e filtros de status
    system_logs.py                       Filtros de auditoria
  views/                                 Views/controllers separados por domínio
    auth.py                              Login, primeiro acesso e recuperação
    users.py                             Perfil e gestão de usuários
    companies.py                         Cadastro e listagem de empresas
    statuses.py                          Gestão de status
    system_logs.py                       Consulta de auditoria
    dashboard.py                         Painel inicial
  management/commands/                   Comandos Django
  migrations/                            Evolução versionada do esquema
  templates/core/                        Telas da aplicação
  static/core/                           CSS e JavaScript
  admin.py                               Gestão no Django Admin
  audit.py                               Registro central de ações auditáveis
  middleware.py                          Auditoria de operações HTTP mutáveis
  urls.py                                Rotas da aplicação
  tests.py                               Testes de autenticação e acesso
onetech/
  settings.py                            Configuração por ambiente
  urls.py                                Rotas principais
manage.py                                Comandos Django
requirements.txt                         Dependências da aplicação
```

O projeto usa o modelo de usuário próprio desde a primeira migração, autenticação e sessões nativas do Django, proteção CSRF e configurações por ambiente. No Django, as views recebem a requisição e exercem o papel de controllers; por isso, os handlers HTTP ficam agrupados por funcionalidade em `core/views/`, sem uma camada de controllers duplicada. PostgreSQL é usado desde a instalação; as migrações do Django são a fonte versionada da estrutura do banco.

## Cadastro de empresas

O cadastro, a listagem e a edição de **Empresas** ficam em **Configurações → Empresas** e são exclusivos do Super Admin. A listagem permite buscar pelo nome, filtrar por cidade, estado e período de cadastro, e ordenar por nome, cidade, estado ou data. O nome cadastrado é o único campo obrigatório; nome fantasia, CNPJ, contato, endereço e logo são opcionais. Logos aceitam JPG, PNG ou WebP, com os mesmos limites de tamanho e dimensão das fotos de perfil.

Empresas e usuários possuem uma chave estrangeira para o catálogo compartilhado de status. O status inicial é **Ativo**; os registros iniciais incluem `active`, `production`, `pending`, `waiting`, `disabled` e `canceled`. Somente Super Admins podem gerenciar o catálogo em **Configurações → Status geral** ou no Django Admin. A listagem mostra a data de criação e permite filtrar por nome/código e período de criação. Todos os status permanecem disponíveis: não podem ser excluídos e, depois de criados, somente o nome pode ser alterado. Cada empresa pode ter seu status alterado no formulário de cadastro/edição.
Para usuários, os status `active` e `production` permitem autenticação; status como `pending`, `waiting`, `disabled` e `canceled` desativam o acesso até que o status seja alterado. O campo técnico `is_active` do Django permanece disponível para bloqueio manual adicional.

Ao informar um CEP brasileiro válido, o formulário consulta o serviço público ViaCEP e preenche logradouro, bairro, cidade e UF. A consulta envia somente o CEP ao ViaCEP; se o serviço estiver indisponível, os campos de endereço continuam editáveis manualmente.

## Log do sistema e auditoria

Em **Log do sistema**, o Super Admin pode consultar os registros de toda a plataforma. Administradores podem consultar somente os registros vinculados à própria empresa; Analistas não têm acesso. Cada registro mantém um ID numérico sequencial e o ID estável do ator para auditoria, além de uma cópia do nome exibido no momento da ação, empresa associada, ação, observação opcional e data/hora. O ID interno não é exibido na tabela. Registros sem empresa associada, como ações globais ou anônimas, ficam visíveis somente ao Super Admin. Os registros são somente leitura e não podem ser excluídos pela aplicação ou pelo Django Admin.

A tela permite filtrar por nome ou ID do usuário, ação, observação e período. A lista é paginada em 50 registros por página. A exportação CSV aplica os mesmos filtros e limites de acesso; ela é transmitida em fluxo para suportar um volume grande de registros. Valores iniciados por caracteres que podem ser interpretados como fórmulas por planilhas são escapados na exportação.

Login, falhas de login e logout são registrados automaticamente. Cadastros e edições de empresas, status, perfil e senha registram a ação e o ID do objeto; formulários oferecem um campo opcional para o usuário explicar o motivo. Ações de redefinição/recuperação de senha e a criação inicial via comando também entram no log. O middleware registra como salvaguarda operações HTTP mutáveis bem-sucedidas (POST, PUT, PATCH e DELETE) que ainda não tenham um evento específico.

Toda nova funcionalidade deve registrar eventos detalhados com `core.audit.record_system_log(request, mensagem, observação_opcional)`. Em tarefas sem uma requisição HTTP, passe `None` como primeiro argumento e use `actor_id="System"`. Em ações do Super Admin direcionadas a uma empresa ou aos usuários dela, informe também `company=empresa` para que o Administrador daquela empresa possa consultar esses eventos. O middleware fornece cobertura genérica para endpoints HTTP, mas não substitui eventos específicos nem a justificativa do usuário quando relevante. A migração preenche o nome dos atores encontrados nos registros antigos, mas mantém esses logs visíveis somente ao Super Admin: como a empresa não era registrada historicamente, não se presume que o vínculo atual do usuário era o mesmo na data da ação.

## Perfil do usuário

No painel, use **Editar** ao lado do nome da conta para abrir o próprio perfil; não há um item de perfil no menu lateral. É possível alterar nome de usuário, nome, sobrenome, e-mail e foto. Administradores também podem rebaixar o próprio nível para Analista. Depois do rebaixamento, não podem elevar o próprio nível novamente. A foto aceita JPG, PNG ou WebP, com limite de 5 MB e 4096 × 4096 pixels. A opção de remover a foto também está disponível no formulário.

A senha pode ser alterada na mesma página, informando a senha atual e confirmando a nova senha. O sistema mantém a sessão autenticada após a troca. Administradores de empresa podem atribuir o nível Administrador ao criar uma conta, mas não promover uma conta existente de Analista para Administrador. Super Admins podem gerenciar os níveis das contas existentes; nenhum formulário da aplicação permite elevar um Administrador ou Analista para Super Admin.

Fotos e futuros documentos são organizados sob um prefixo por empresa: logos em `companies/<uuid>/logos/`, fotos de usuários em `companies/<uuid>/users/<uuid>/profile/` e documentos em `companies/<uuid>/documents/`. Fotos de Super Admins, que não pertencem a uma empresa, ficam em `system/users/<uuid>/profile/`. A pasta lógica da empresa passa a existir no armazenamento quando o primeiro arquivo é gravado; não criamos diretórios vazios, pois storages de objetos como S3 trabalham com prefixos, não com pastas reais.

Os arquivos locais ficam em `media/`, excluídos do Git, e não são publicados diretamente pela URL de mídia. As imagens são entregues por endpoints autenticados, que autorizam o próprio usuário, usuários da mesma empresa ou o Super Admin, conforme o arquivo. Para PDFs, CSVs e outros documentos, manteremos o mesmo padrão: armazenamento privado e download por uma rota que valide a empresa do usuário. Em produção, use armazenamento persistente privado, não exponha `MEDIA_ROOT` diretamente pelo servidor web e faça backup conforme a política de retenção do sistema.

## Recuperação de senha

A tela de login já permite abrir o formulário de recuperação por nome de usuário ou e-mail. As telas de confirmação, definição de nova senha com token seguro do Django e conclusão também estão preparadas. O envio não está configurado: nenhum e-mail é enviado e a senha só pode ser alterada ao acessar a tela final com um token válido. Para ativar o fluxo completo, ainda será necessário configurar o provedor de e-mail e conectar o formulário de solicitação à geração e entrega dos links temporários.

## Referências de produto e funcionalidades planejadas

Os materiais de referência fornecidos estão preservados em `doc_drive/`:

- `Portal Contábil One Group.html`: protótipo navegável que detalha a navegação, telas, dados de demonstração e interações.
- `Mapa da Plataforma OneTech.html`: mapa de telas, módulos, serviços centrais, perfis, conectores e fluxo de referência.
- `Portal Contábil One Group.md`: observação sobre o protótipo e seus dados fictícios.
- `Proj - Contabilidade Digital - Claude Code.pdf`: documento complementar de referência do projeto.

O produto pretendido é um portal multiempresa para escritórios contábeis. O protótipo descreve sete telas: Painel, Clientes, Agenda de prazos, Fluxo DAS, tela de módulo reutilizável, Segurança e LGPD, e Configurações e conectores. Prevê sete módulos com 92 rotinas: Fiscal, Atendimento e Relacionamento, Gestão do Escritório, Contábil, Departamento Pessoal, Societário e Legalização, e Financeiro e BPO.

Roadmap indicado nos materiais:

1. Fiscal, Atendimento e Relacionamento, e Gestão do Escritório.
2. Contábil e Departamento Pessoal.
3. Societário e Legalização, e Financeiro e BPO.

O fluxo DAS ponta a ponta é a referência de MVP de automação: captura de documentos, validação e tratamento de exceções, segregação de receitas, cálculo de alíquota/Fator R, checagem de limites, preparação do PGDAS-D e entrega ao cliente. Os materiais também descrevem serviços compartilhados a planejar: isolamento por escritório/carteira/cliente, permissões por perfil, auditoria, motor de prazos, tarefas e exceções, hub de documentos, notificações e cofre de credenciais.

Esse escopo é referência de produto, não funcionalidade já entregue. O sistema atual contém autenticação, edição de perfil, painel inicial e telas preparadas para recuperação de senha; os módulos e rotinas contábeis deverão ser implementados gradualmente, com regras e testes próprios. Os dados apresentados nos protótipos são fictícios e não são enviados a órgãos públicos.

## Contas e níveis de acesso

O modelo de usuário suporta estes níveis:

- **Super Admin** (`super_admin`): conta inicial com acesso total ao Django Admin.
- **Administrador** (`admin`): pode cadastrar e administrar usuários vinculados somente à própria empresa.
- **Analista** (`analyst`): nível operacional.

O login protege a página inicial e apresenta o nome do usuário autenticado. O Django Admin em `/admin/` e o menu **Configurações** são exclusivos do Super Admin, inclusive quando acessados diretamente pela URL. Administradores de empresa não recebem acesso ao Django Admin.

Para provisionar uma conta adicional por linha de comando, informe `--role admin` ou `--role analyst`, a senha e `--company-id` com o UUID da empresa. O comando é idempotente e nunca redefine contas existentes.

## Cadastro de usuários

Super Admins e Administradores podem cadastrar e editar contas em **Usuários**. O Super Admin pode gerenciar usuários de qualquer empresa; o Administrador lista, cadastra e edita somente usuários da própria empresa. Para Administradores, a empresa fica fixa no formulário e não pode ser alterada nem por envio direto de outra empresa. Cada usuário criado nesse fluxo pode receber somente os níveis **Administrador** ou **Analista**; a conta Super Admin inicial não aparece para edição nesse cadastro. São informados usuário, nome, sobrenome, e-mail, empresa, nível de acesso, status, foto e senha inicial. Uma senha temporária definida ao cadastrar ou redefinir a senha exige troca no próximo acesso. Até concluir a troca, o usuário não acessa outras áreas da plataforma.

A empresa é protegida por relacionamento no banco: contas não Super Admin não podem ser salvas sem uma empresa. A exclusão de empresas vinculadas a usuários fica bloqueada. Administradores e Analistas não têm acesso ao Django Admin; somente Super Admins podem entrar. Uma migração de dados remove acesso administrativo de contas de empresa já existentes. Alterações de usuários e trocas de senha também são registradas no log do sistema.

## Segurança e configuração

- Mantenha `.env` fora do Git e use uma chave secreta exclusiva por ambiente.
- A conta PostgreSQL `vinicius` com superusuário é apenas para desenvolvimento local; use uma conta de aplicação com privilégios mínimos em produção.
- `DJANGO_DEBUG=True` é somente para desenvolvimento; use `False` em produção.
- Configure `DJANGO_ALLOWED_HOSTS` para os domínios reais do ambiente.
- Use senhas fortes e configure HTTPS antes de disponibilizar o serviço publicamente.
- Nunca use a senha inicial de desenvolvimento em produção.

## Estado do produto

Neste estágio existem login, logout via POST com proteção CSRF, edição de perfil com foto e senha, cadastro e listagem de empresas, painel autenticado com navegação planejada, modelo de usuários com níveis iniciais e persistência PostgreSQL. As telas de recuperação e redefinição de senha estão preparadas, mas o envio de e-mails ainda não está configurado. O painel segue a identidade visual do protótipo, mas deixa indicadores e obrigações vazios até existirem dados reais. Plano de contas, rotinas contábeis e regras de autorização por módulo ainda serão definidos e implementados em etapas futuras.
