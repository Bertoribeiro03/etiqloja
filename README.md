# EtiqLoja V7

**Sua expedição, mais simples.** Aplicativo desktop para Windows x64 que organiza documentos de expedição de e-commerce: etiqueta de transporte, DANFE simplificada e lista de embalagem, com conferência por rastreio, prévia e geração de PDF.

**Versão 7.0.1** para Windows x64. Consulte os [Releases](https://github.com/Bertoribeiro03/etiqloja/releases) para obter a versão estável disponível.

[Fontes correspondentes e avisos das bibliotecas](FONTES.md) · [Instalação e pré-requisitos](INSTALACAO.md)

## O que o programa faz
- Importa PDFs e utiliza leitura de texto, imagem e OCR local quando necessário; associa documentos por rastreio, aponta divergências e evita associações incertas.
- Modo unificado: composição em 100 × 150 mm, preservando a etiqueta de envio e o DANFE; a lista inteira passa a páginas complementares para três ou mais linhas distintas ou falta de espaço.
- Modo Separar: etiqueta de envio e DANFE em folhas individuais de 100 × 150 mm em retrato, com proporção e margens; lista de embalagem independente.
- Prévia, seleção de páginas ou volumes, geração de PDF, histórico, diagnóstico, temas claro/escuro, confirmação e avisos antes da impressão.
- Monitoramento Windows e leitura USB opcional da MDK-006 em condições verificadas. O estado do driver não comprova saída física.
- Verificação manual da última versão estável pelo GitHub. Sem downloads automáticos ou envio de documentos.

## Instalação
Consulte [Instalação](INSTALACAO.md) e [Manual](src/MANUAL.md). Antes de baixar, confirme a tag, a origem, a assinatura (quando disponível) e o SHA-256 do arquivo. Cada Release identifica o instalador fornecido, a integridade do arquivo e a versão correspondente.

## Código e construção
O pacote inclui Python. É necessário ter o Microsoft Visual C++ v14 Redistributable x64 instalado. Consulte os [pré-requisitos](INSTALACAO.md). Para desenvolver, use a versão e os hashes definidos nos arquivos de dependências do código correspondente; consulte o [guia de desenvolvimento](DESENVOLVIMENTO.md), os scripts de construção e testes. Não use PDFs reais para testes públicos. A amostra sintética é destinada apenas a validação, nunca à expedição. Consulte os scripts e as instruções de construção correspondentes à versão distribuída.

## Dados e suporte
O fluxo normal é local e independe de contas de IA. A opção de verificar atualizações usa internet; o GitHub recebe dados de conexão. O aplicativo não emite notas fiscais, não confirma status fiscal e não substitui a conferência física. Contato: etiqloja@gmail.com. Não envie dados de compradores.

## Licença
O código próprio é licenciado sob AGPL-3.0-only. Preserve os avisos e o texto integral da licença. As dependências possuem licenças próprias. Consulte [Licenças](src/LICENCAS.md), [Créditos](src/assets/juridico/EtiqLoja_Creditos.md), [Termos](src/assets/juridico/EtiqLoja_Termos_de_Uso.md), [Privacidade](src/assets/juridico/EtiqLoja_Politica_de_Privacidade.md) e [Histórico](HISTORICO.md).
