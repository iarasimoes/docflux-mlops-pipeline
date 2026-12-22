# DocFlux | Triagem incremental de documentos

Projeto final de Orquestração de Workflow • PUC Minas • Heraldo Daniel Rodrigues Moraes, Iara Simões e Igor Yuri Joseph da Silva

[Relatório acadêmico em PDF](DocFlux_Academico.pdf)

## Acesso ao vídeo

A apresentação do grupo está em edição. O link do YouTube ficará disponível nesta seção.

## Problema e escopo

Uma equipe recebe PDFs em uma pasta. Há cópias com nomes diferentes, documentos incompletos e arquivos ilegíveis. O objetivo é reduzir a conferência repetitiva e separar as exceções sem duplicar os resultados. O exemplo usa somente dados sintéticos, sem uma API paga. O tema escolhido é arquitetura Medalhão com ingestão incremental por conteúdo.

## Início rápido

No Windows, extraiam a pasta inteira, abram o Docker Desktop com containers Linux e executem INICIAR_WINDOWS.cmd. O script inicia os serviços locais e aguarda as interfaces. Para parar sem apagar os volumes, usem PARAR_WINDOWS.cmd. No Linux usem bash iniciar.sh. Os comandos manuais estão abaixo.



## Testar sem misturar os dados

Esta cópia usa o projeto Compose `docflux-revisado` e a imagem `docflux-local:rev1`. Ela inicia com volumes próprios, sem importar o histórico da versão anterior. As portas locais continuam iguais. Se estiver testando no mesmo computador, pare a cópia anterior na pasta dela com `docker compose stop` antes de iniciar esta. Para voltar, pare esta cópia e execute `docker compose start` na pasta anterior. Para manter o portal compartilhado disponível, prefira fazer o ensaio em outro computador.

## Executar do zero

Em uma máquina com Docker Engine e Compose v2.20 ou superior, entre na pasta que contém compose.yaml. A primeira construção baixa a imagem Python e as dependências. Para facilitar a reprodução, use Linux x86-64.

```bash
docker compose config -q
docker compose build prefect
docker compose up -d --no-build
docker compose ps
docker compose logs -f fluxo
```

Aguarde o servidor Prefect ficar saudável e o primeiro lote terminar. Ctrl+C encerra a visualização do log. A primeira inicialização gera dez PDFs. O agendador do Prefect cria um lote a cada 30 segundos (INTERVALO). O processo serve executa um fluxo por vez, inclusive no treino semanal de domingo às 03h de Brasília. Lotes podem ficar na fila. O fluxo consulta a pasta periodicamente. Não há gatilho por evento de arquivo. O painel tem um botão de atualização.

- [MLflow](http://127.0.0.1:15051) — veja o experimento DocFlux - Classificacao e o modelo docflux-documentos em Models.
- [Painel](http://127.0.0.1:18512) — indicadores, categorias, revisões e lotes.
- [Prefect](http://127.0.0.1:14221) — em Runs, abra uma execução para ver tarefas, estados e logs. Em Deployments confira docflux-lote e docflux-treinamento. Abra em Runs um lote com novos PDFs e veja Bronze → Silver → Classificar → Gravar. Gold consulta a visão SQL ao fim do lote, inclusive quando todos os PDFs são repetidos.
- Em uma VPS use um túnel SSH administrativo que mantenha as mesmas portas locais. Os serviços não possuem autenticação própria. Não publique as interfaces na internet.
- Para interromper, use `docker compose stop`. Para retomar, use `docker compose start`. Os volumes dados, registro e historico mantêm os resultados e os metadados do Prefect. Não remova esses volumes para preservar o histórico.

Na primeira instalação também é possível usar `docker compose up` em primeiro plano. Ao atualizar o código, reconstrua a imagem com os comandos acima. O arquivo lock.txt fixa SQLAlchemy 2.0.44. Com 2.1.10 e Prefect 3.4.25, a inserção de execuções pelo agendador falhou no ensaio local.

## Ferramentas e justificativas

| Ferramenta | Por que a escolhemos |
|---|---|
| Prefect | Transforma funções Python em tarefas com histórico, agendamento e retentativas. Para dois fluxos no mesmo computador, serve evita administrar um pool de workers. |
| Docker Compose | Reúne os quatro serviços, as dependências e os volumes com uma configuração reproduzível. |
| pypdf e ReportLab | Extraem texto selecionável e geram os PDFs fictícios da demonstração. |
| SQLite | Permite impor unicidade por hash e consultar a visão Gold com um volume local e baixa concorrência. |
| scikit-learn | Permite comparar três classificadores com a mesma representação TF-IDF. |
| MLflow | Registra métricas, artefatos e o alias que identifica o modelo usado nas previsões. |
| Streamlit | Permite revisar PDFs, acompanhar lotes e conferir decisões em Python. |

## Arquitetura

```mermaid
flowchart TD
 A[Pasta de entrada] --> B[Prefect lista os PDFs]
 B --> C{Conteúdo conhecido?}
 C -->|Sim| D[Contabilizar repetição]
 C -->|Não| E[Bronze • PDF original]
 E --> F[Silver • extração e normalização]
 F -->|Erro de leitura| G[Quarentena]
 T[Prefect • treinamento] --> R[MLflow • champion]
 R --> M[Classificar com TF-IDF]
 F -->|Texto| M
 M --> H{Critérios atendidos?}
 H -->|Não| I[Revisão humana]
 H -->|Sim| J[Gold • totais por categoria]
 J --> K[Streamlit]
 I --> K
 G --> K
```

1. **Bronze** mantém o original em data/bronze por SHA-256. O conteúdo é lido para calcular a chave em cada passagem. Extração e classificação só ocorrem para conteúdo novo. Alterações binárias criam versões distintas e não apagam as anteriores.
2. **Silver** usa pypdf e normaliza espaços. O modelo sugere uma categoria. Se o registro ou o modelo falhar, as regras originais assumem a classificação e a inferência registra Contingência. O primeiro valor em reais é guardado em centavos. Empate ou valor ausente exige revisão. O SQLite guarda os registros individuais em documentos. Texto ausente, arquivo protegido, mais de 20 páginas ou erro de leitura tratado levam à quarentena.
3. **Gold** é uma visão SQL que agrupa apenas classificados por tipo e soma seus valores. A tabela lotes registra o ID de execução e as contagens. Compare o ID com o Prefect. Datas armazenadas em UTC e exibidas em horário de Brasília.

## Decisões e limites

Prefect permite reutilizar funções Python e coordenar tarefas, retentativas e rastreamento, sem um pool distribuído. O Airflow também oferece agendamento e histórico. Preferimos o Prefect para reaproveitar o código Python com decoradores e executar os dois fluxos com um único processo serve, sem configurar um executor do Airflow. O SQLite atende à baixa concorrência desta demonstração. O painel e o fluxo compartilham o volume, com gravações curtas serializadas pelo banco. Prefect mantém seu próprio banco separado. Para maior concorrência, avaliar PostgreSQL. As regras de contingência exigem ao menos duas expressões e uma única categoria vencedora.

A chave primária e INSERT ON CONFLICT evitam duplicidade. Cada documento é confirmado separadamente. Em caso de falha parcial, a repetição preserva os já gravados. O resumo de lote só é gravado ao final. A Bronze e o banco não formam uma transação única. Falhas de infraestrutura nas tarefas admitem duas novas tentativas após três segundos cada. Erros de PDF previstos são resultados de negócio, sem interromper o lote. Os arquivos permanecem na entrada, então a contagem de repetidos é por execução. Corrija um PDF em quarentena e envie uma nova versão. Use somente arquivos confiáveis, pequenos e sintéticos. Sem OCR, validação fiscal ou suporte a dados reais sensíveis.

## Modelagem e MLOps

![Relatório no portal](DocFlux_ML.png)

O fluxo docflux-treinamento gera 1.500 textos sintéticos, 300 por classe. Os dez formatos de texto são divididos por grupo antes da vetorização. Seis formatos compõem o treino, dois a validação e dois o teste. O código verifica se há exemplos idênticos após retirar números. Os grupos compartilham vocabulário. As frases de ruído foram incluídas para representar referências a outros tipos de documento. Os dados não vêm de clientes. Não há reaprendizado automático com revisões.

Com semente 2027, cada candidato usa TF-IDF de palavras e pares de palavras. A seleção maximiza F1 macro na validação para dar o mesmo peso às cinco categorias. O vencedor é ajustado de forma determinística apenas nos 900 textos de treino, avaliado ao final em 300 textos de teste e registrado em formato skops. A publicação verifica o carregamento e a forma das probabilidades antes de atribuir o alias champion. O fluxo salva a versão usada em cada nova previsão. Os 293 acertos em 300 exemplos no ensaio local medem o texto sintético antes do encaminhamento para revisão. Não representam a precisão de leitura de PDFs reais.

Na primeira inicialização o serviço fluxo treina automaticamente se faltar o alias. Para um novo ciclo, abra Deployments → docflux-treinamento → Quick run. Os três ajustes usam map e podem ocorrer em paralelo. Com a mesma divisão de dados, o vencedor precisa de F1 macro de validação de pelo menos 0,90 e, se houver champion, deve superá-lo. Em empate, a versão atual continua ativa. O teste fica reservado para avaliar o candidato aprovado. Execuções sem promoção aparecem no Prefect e no experimento do MLflow. O portal lista as versões registradas. O modelo é consultado no primeiro documento novo de cada lote e recarregado se a versão mudar. A indisponibilidade em tempo de execução leva a regras locais. Documentos já persistidos não recebem uma segunda inferência automática.

A aprovação automática exige probabilidade estimada de pelo menos 76%, duas expressões da classe e valor legível. O limite é uma escolha didática. O SVM utiliza calibração com três divisões internas. A classificação manual pode alterar o resultado atual, mas a sugestão e a confiança originais permanecem registradas.

Envie 05-teste-ml.pdf e 06-teste-ml.pdf em Enviar PDFs. Confira a previsão de boleto e o encaminhamento do documento ambíguo para revisão. Na página Inteligência artificial, consulte as abas de comparação, matriz e uso no portal. Execute apenas com registros e artefatos de confiança. A interface local do MLflow também permite alterar o registro.

### O que pode dar errado com o modelo

O vocabulário do treino sintético se sobrepõe às expressões da regra de evidência. Um teste exploratório da equipe em 20/12/2026 ilustra o risco. Um boleto sem a palavra “boleto” recebeu a sugestão Nota fiscal com 94% de confiança. Uma receita com “cobertura” recebeu Apólice com 98%. Nos dois casos, faltaram duas expressões da classe sugerida e a decisão foi encaminhada para revisão. Um comprovante Pix teve 57% e também ficou abaixo do limite. Um DANFE com ICMS recebeu a sugestão correta de Nota fiscal com 99%. São exemplos relatados pela equipe, fora da avaliação de 300 textos. A regra reduz erros, mas também pode falhar. Para uso real, precisamos de textos mais variados e de uma avaliação independente.

## Demonstração reproduzível

Parta de um volume novo e aguarde cada execução antes de iniciar outra. O botão de atualização do painel somente relê os dados.

| Etapa | Resultado esperado |
|---|---|
| Primeiro lote | 10 únicos, 10 classificados, 2 por categoria |
| Repetição | 10 repetidos e nenhum novo |
| Extras | 11 repetidos, 1 revisão e 1 quarentena. Total de 12 únicos |
| Nova repetição | 13 repetidos, 12 únicos no banco |

```bash
docker compose exec -e DOCFLUX_ML=0 fluxo python -m unittest -v
docker compose exec fluxo python documentos.py --extras
docker compose exec fluxo touch data/simular-falha
docker compose logs --tail 80 fluxo
```

Os extras introduzem uma cópia renomeada, um PDF ambíguo e um inválido. O marcador simula uma falha transitória na próxima tarefa Bronze. Confira Retry 1/2 e a recuperação no histórico. Se o agendamento consumiu os extras antes da consulta, abra o lote correspondente na interface. Para inserir um arquivo adicional use `docker compose cp exemplo.pdf fluxo:/app/data/entrada/exemplo.pdf` com permissão de leitura. Para editar a aplicação, refaça o build.

### Falha final do fluxo

Ambos os fluxos têm um callback on_failure. Em uma instalação de teste, use `docker compose exec fluxo touch data/simular-falha-lote` para interromper um único lote de propósito. Abra Execuções → Falhas de fluxo e compare o ID com a execução Failed no Prefect. O próximo horário dispara outro lote. Um retry recuperado não gera esse aviso. Se o processo morrer ou o próprio SQLite ficar inacessível, o registro local pode faltar. Consulte também o Prefect.

## Demonstração do portal

![Visão geral com dados sintéticos, após os extras](DocFlux_Portal.png)

Em uma instalação nova, executem a demonstração de extras antes dos testes manuais para reproduzir as contagens da tabela. Arquivos enviados anteriormente podem aparecer como repetidos.

1. Extraia o ZIP também no computador usado para gravar. Em **Enviar PDFs**, escolha 01-boleto.pdf e 02-copia.pdf da pasta demonstracao. São cópias idênticas. Só uma entra na fila, mesmo se trocar o nome. A página acompanha o último envio a cada cinco segundos enquanto estiver aberta.
2. Em **Documentos**, localize o boleto, navegue pela prévia, abra o texto e confira o valor de R$ 850,45. Os filtros de nome, categoria e situação afetam o CSV. O portal permite até dez PDFs por envio de até 5 MB cada. Arquivos com cabeçalho inválido são recusados pelo portal. A quarentena do fluxo é testada com o gerador de extras.
3. Envie 03-revisao.pdf. Depois do próximo lote, selecione o arquivo em **Revisão**. O exemplo de instrumento particular tem apenas uma pista de contrato. Confirme Contrato, 430,00, responsável e justificativa. O resultado atual muda na visão Gold. O registro do lote anterior permanece igual.
4. Envie 04-corrigido.pdf. Após a classificação, em **Quarentena**, escolha invalido.pdf e associe a nota de R$ 320,00 como substituta fictícia. Confira o nome e o conteúdo antes de confirmar. A associação é manual e não verifica equivalência documental. O arquivo problemático fica no histórico, mas sai da lista de pendências. A substituição não soma o valor duas vezes.
5. Consulte **Auditoria** para ver as decisões e **Execuções** para comparar os lotes. O responsável é autodeclarado. Eventos são persistidos no SQLite, sem assinatura nem garantia de imutabilidade. Não há autenticação própria. Use somente em ambiente privado com PDFs sintéticos de confiança. Mantenha a interface protegida e sem exposição direta à internet.

Execute `bash verificar.sh` na pasta do projeto para testar as interfaces, os 18 testes automatizados e dois lotes. Para interromper apenas esta versão, use `docker compose stop` nesta pasta.
