# Connect Contábil: estrutura do front-end

Protótipo: [index.html](index.html) · Link: https://claude.ai/artifact/BhYA3qSrucKwSsqb3pPDHy

## Layout

- **Menu à esquerda:** logo do Connect Contábil, o módulo, a área de Configurações e os departamentos.
- **Topo:** caminho da tela (ex.: Módulo de contabilidade › Departamento contábil › Apuração) e escolha da competência (mês).
- **Área principal:** muda conforme o item escolhido no menu.
- **Celular:** o menu vira uma gaveta, aberta pelo botão no topo.

## Módulo de contabilidade

### Configurações e parâmetros (área única)

Fica num lugar só, acima dos departamentos, e vale para todos eles. Não existe configuração dentro de cada departamento.

1. **Cadastro da empresa:** nome, CNPJ, endereço, regime, quadro societário e demais dados cadastrais.
2. **Estrutura do Domínio:** acumuladores, verbas e demais configurações do ERP Domínio.
3. **Plano de contas:** parâmetros e controle do plano de contas da empresa.
4. **Usuários e hierarquia:** usuários internos, níveis de acesso e usuários do cliente.
5. **OnView:** parâmetros do portal do cliente, do portal do empregado e do portal do time interno.
6. **Gesta:** parâmetros do workflow (tarefas, prazos e responsáveis).

### Departamentos

| Departamento | Situação |
|---|---|
| Departamento contábil | 5 pilares definidos |
| Departamento fiscal | 5 pilares definidos |
| Departamento pessoal | 5 pilares definidos |
| Paralegal | Funcionalidades em definição |
| Financeiro | Funcionalidades em definição |
| CS | Funcionalidades em definição |

### Pilares (Contábil, Fiscal e Pessoal)

Cada departamento segue a mesma sequência de entrega do mês:

1. Importação de documentos e dados
2. Lançamento
3. Apuração
4. Conferência e envio
5. Auditoria pós-entrega (monitoramento da entrega)

Ao abrir um departamento, aparece a sequência dos 5 pilares com quantas empresas estão em cada um, a lista de empresas com etapa, progresso, responsável e situação, e as atividades recentes.

## Funções dentro de cada pilar

> Sugestões iniciais, ainda a validar com a equipe.

### Departamento contábil

| Pilar | Funções |
|---|---|
| Importação de documentos e dados | Extratos bancários · Notas fiscais (XML) · Integração da folha · Documentos do cliente |
| Lançamento | Conciliação bancária · Lançamentos automáticos · Lançamentos manuais · Pendências com o cliente |
| Apuração | Balancete · DRE · Balanço patrimonial · IRPJ e CSLL |
| Conferência e envio | Checklist de fechamento · Revisão do supervisor · Envio ao cliente · ECD e ECF |
| Auditoria pós-entrega | Monitor de entregas · Retificações · Indicadores de qualidade · Histórico da empresa |

### Departamento fiscal

| Pilar | Funções |
|---|---|
| Importação de documentos e dados | XML de NF-e, NFS-e e CT-e · Download nos portais · Notas canceladas · Documentos do cliente |
| Lançamento | Escrituração de entradas · Escrituração de saídas · Ajustes e créditos · Retenções |
| Apuração | Simples Nacional · ICMS, ST e DIFAL · ISS · PIS e COFINS |
| Conferência e envio | Conferência de guias · Envio de guias · SPED Fiscal e Contribuições · DCTFWeb e EFD-Reinf |
| Auditoria pós-entrega | Monitor de entregas · Malha e pendências · Retificações · Certidões negativas |

### Departamento pessoal

| Pilar | Funções |
|---|---|
| Importação de documentos e dados | Ponto e variáveis · Admissões e desligamentos · Férias e afastamentos · Benefícios |
| Lançamento | Eventos da folha · Pró-labore · Autônomos (RPA) · Adiantamentos |
| Apuração | Folha de pagamento · Férias e rescisões · INSS, FGTS e IRRF · Provisões |
| Conferência e envio | Conferência da folha · eSocial · FGTS Digital · Holerites e guias |
| Auditoria pós-entrega | Monitor do eSocial · Pendências e retornos · Auditoria de encargos · Histórico do colaborador |

## Pendências

- Definir os pilares e as funções de Paralegal, Financeiro e CS.
- Validar as funções sugeridas em cada pilar.
- A logo é provisória, e as cores ficam como estão por decisão da equipe.
- Empresas, responsáveis e números do protótipo são exemplos.
