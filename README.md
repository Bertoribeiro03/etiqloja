<div align="center">

<img src="src/assets/EtiqLoja_icone_realista_512.png" alt="Ícone do EtiqLoja" width="150" />

# ETIQLOJA

### Sua expedição, mais simples.

**📦 Organização • 🖨️ Impressão • 🚚 Expedição**

Organize etiquetas de transporte, DANFEs simplificadas e listas de embalagem em uma única solução local para Windows.

[![Baixar instalador](https://img.shields.io/badge/BAIXAR-Windows%20x64-167D63?style=for-the-badge&logo=windows&logoColor=white)](https://github.com/Bertoribeiro03/etiqloja/releases/download/v7.0.1/EtiqLoja-7.0.1-x64.exe)
[![Manual](https://img.shields.io/badge/MANUAL-Como%20usar-2563EB?style=for-the-badge)](src/MANUAL.md)
[![Guia visual](https://img.shields.io/badge/GUIA%20VISUAL-Expedicao-167D63?style=for-the-badge)](#fluxo-tiktok-shop)
[![Instalação](https://img.shields.io/badge/INSTALAÇÃO-Requisitos-475569?style=for-the-badge)](INSTALACAO.md)
[![Releases](https://img.shields.io/badge/RELEASES-Versões-7C3AED?style=for-the-badge&logo=github&logoColor=white)](https://github.com/Bertoribeiro03/etiqloja/releases)

[![Histórico](https://img.shields.io/badge/HISTÓRICO-O%20que%20mudou-0E7490?style=for-the-badge)](HISTORICO.md)
[![Licença](https://img.shields.io/badge/LICENÇAS-Créditos-475569?style=for-the-badge)](src/LICENCAS.md)
[![Suporte](https://img.shields.io/badge/SUPORTE-Reportar%20erro-B45309?style=for-the-badge)](https://github.com/Bertoribeiro03/etiqloja/issues)

![Windows x64](https://img.shields.io/badge/Windows-x64-0078D4)
![Versão](https://img.shields.io/badge/Versão-7.0.1-167D63)
![Licença](https://img.shields.io/badge/Licença-AGPL--3.0-805AD5)
![Modo de operação](https://img.shields.io/badge/Processamento-Local-1F2937)

<img src="src/assets/EtiqLoja_banner_jornada.png" alt="EtiqLoja — da etiqueta à entrega" width="760" />

</div>

## 📦 Visão geral

O EtiqLoja nasceu de uma necessidade real de expedição no e-commerce: reduzir o trabalho manual de organizar documentos de cada pedido, mantendo os dados localmente. É gratuito e de código aberto, com interface em português e funcionamento normal offline.


> [!IMPORTANT]
> **Compatibilidade atual — TikTok Shop Brasil.** O EtiqLoja 7.0.1 foi desenvolvido especificamente para os PDFs originais de expedição exportados do TikTok Shop Brasil, com base em testes reais nessa plataforma. Shopee, Mercado Livre e outros marketplaces ainda não foram testados nem homologados. Integrações futuras poderão ampliar a compatibilidade; quem quiser experimentar outros formatos deve realizar testes isolados, sem garantia de leitura correta e sem utilizar documentos não conferidos para despachar pedidos. O EtiqLoja é independente e não possui vínculo oficial com o TikTok Shop.

## 🧭 Acesso rápido

| Quero... | Acessar |
|---|---|
| Baixar a versão atual | [Instalador Windows x64](https://github.com/Bertoribeiro03/etiqloja/releases/download/v7.0.1/EtiqLoja-7.0.1-x64.exe) |
| Instalar e atualizar | [Guia de instalação](INSTALACAO.md) |
| Ver o fluxo do TikTok Shop | [Da exportação à impressão](#fluxo-tiktok-shop) |
| Aprender a usar | [Manual do usuário](src/MANUAL.md) |
| Ver mudanças | [Histórico de versões](HISTORICO.md) |
| Desenvolver e contribuir | [Guia de desenvolvimento](DESENVOLVIMENTO.md) |
| Consultar fontes e licenças | [Fontes correspondentes](FONTES.md) · [Licenças](src/LICENCAS.md) |
| Reportar erro | [Issues](https://github.com/Bertoribeiro03/etiqloja/issues) |

## ✨ Principais funcionalidades

- **Importação e conferência:** leitura de PDFs, imagens e OCR local quando necessário; associação por rastreio, verificação de inconsistências e identificação de duplicidades.
- **Modo unificado:** etiqueta de transporte e DANFE em 100 × 150 mm, com lista de embalagem na mesma página quando houver espaço e condições de legibilidade. Três ou mais linhas distintas ou falta de espaço levam a lista completa à página complementar.
- **Modo Separar:** etiqueta de envio e DANFE em páginas individuais de 100 × 150 mm, com lista independente.
- **Prévia e PDF:** navegação por páginas, seleção de volumes, conferência e exportação.
- **Impressão:** seleção de impressora, cópias, avisos e confirmação prévia do operador.
- **Interface:** temas claro e escuro, histórico local, diagnóstico e Central de Ajuda com códigos de erro e orientações.
- **Atualizações:** consulta manual ao GitHub Releases, sem instalação automática.
- **Privacidade:** funcionamento normal local, sem cadastro próprio, telemetria ou envio automático de documentos.


<a id="fluxo-tiktok-shop"></a>

## 🗺️ Da exportação à impressão — passo a passo

<div align="center">

<a href="docs/fluxo-tiktok-shop.png"><img src="docs/fluxo-tiktok-shop.png" alt="Infográfico com oito etapas do TikTok Shop ao EtiqLoja: exportação, download, importação, conferência, organização, prévia, impressão e expedição" width="760" /></a>

<sub>Clique na imagem para abrir o guia em resolução completa.</sub>

</div>

**Fluxo validado com o TikTok Shop Brasil.** Comece com os PDFs originais, sem editar, recortar ou reorganizar suas páginas antes de importá-los.

```mermaid
flowchart TD
    A["1. TikTok Shop: configurar documentos"] --> B["2. Gerar e baixar os PDFs do mesmo lote"]
    B --> D["3. EtiqLoja: importar os arquivos juntos"]
    D --> E["4. Ler, associar e conferir rastreios e documentos"]
    E --> F{"Existem pendências?"}
    F -->|Sim| G["Corrigir na origem e conferir novamente"]
    G --> D
    F -->|Não| H["5. Escolher como organizar as etiquetas"]
    H --> I["6. Conferir a prévia; gerar PDF se desejar"]
    I --> K["7. Configurar impressora, papel e cópias"]
    K --> L["8. Confirmar, imprimir e conferir no papel"]
    classDef inicio fill:#167D63,color:#fff,stroke:#11614c
    classDef alerta fill:#B45309,color:#fff,stroke:#92400e
    class A,L inicio
    class F,G alerta
```

### 1. 📲 Configure a exportação no TikTok Shop

No Seller Center, selecione os pedidos que deseja expedir e abra as **Opções de formato de documento**. Use a configuração validada:

| Opção | Configuração recomendada |
|---|---|
| Etiqueta de envio | A6 |
| Lista de embalagem (quando utilizada) | A6 |
| NF-e / DANFE simplificado | A6 |
| Layout da etiqueta de envio e lista de embalagem | **Imprimir em 2 páginas** |
| Formato de arquivo | **PDF** |

A lista de seleção é opcional na operação do TikTok Shop; não é uma fonte de importação validada no EtiqLoja. A lista de embalagem também é opcional, conforme o modo de documentos selecionado no aplicativo.

### 2. 📥 Gere e baixe os documentos

Conclua a criação e o download dos PDFs referentes aos **mesmos pedidos**:

- **PDF de expedição:** etiqueta de envio (transporte), acompanhada da lista de embalagem quando escolhida. Com o layout de duas páginas, cada documento fica em sua página.
- **PDF fiscal:** DANFE simplificado (NF-e) dos mesmos pedidos.

Guarde os dois arquivos originais. Não confunda o DANFE com o XML da nota fiscal, nem misture lotes diferentes.

### 3. 📂 Importe os PDFs no EtiqLoja

Abra a área **Etiquetas** e clique em **Adicionar PDFs** (Ctrl+O), ou arraste os arquivos para a área de importação. Você pode selecionar os dois PDFs juntos, de uma só vez.

Por padrão, as opções **Transporte**, **DANFE** e **Lista** vêm marcadas. Se não exportou a lista de embalagem, desmarque **Lista** antes da conferência. Sem ela, as unidades e peças não são apuradas. As opções permitem selecionar individualmente os documentos que entrarão na validação e na saída; retirar o DANFE da impressão não dispensa as obrigações fiscais.

### 4. 🔍 Leia e confira os pedidos

O EtiqLoja identifica os documentos pelas informações e rastreios encontrados nos PDFs, associa as páginas de cada volume e utiliza OCR local quando necessário. Confira os pedidos e volumes reconhecidos, documentos associados, SKU, variações, unidades comerciais e quantidade de peças quando esses dados estiverem disponíveis.

Se houver documentos ausentes, códigos ilegíveis, duplicidades, divergências ou associações ambíguas, revise os avisos e corrija os arquivos de origem. Não aprove um pedido por suposição.

### 5. 🧩 Escolha como organizar as etiquetas

- **Unificado (padrão):** etiqueta de transporte e DANFE em uma folha; a lista de embalagem acompanha quando houver espaço e legibilidade. Com três ou mais linhas distintas de produto/variação, ou espaço insuficiente, a lista completa passa para a página complementar do mesmo volume.
- **Separar:** marque a opção **Separar** para gerar os documentos em páginas individuais, agrupados por volume.

| Exemplo de pedido | Como fica a saída no modo unificado |
|---|---|
| Uma ou duas linhas distintas de produto | Lista na folha principal se couber com segurança. |
| Três ou mais produtos/variações distintos | Lista completa na folha complementar, logo após a etiqueta do volume. |
| Várias peças do mesmo SKU e variação | Podem pertencer à mesma linha; confira a quantidade reconhecida. |

O número de peças não é necessariamente igual ao número de linhas ou kits comprados. Confira a lista original para separar corretamente a mercadoria.

O formato de referência já vem preparado em **100 × 150 mm (10 × 15 cm)**. Você não precisa montar a etiqueta manualmente.

### 6. 👁️ Confira a prévia e ajuste se necessário

Navegue pelas páginas, revise dados, códigos de barras, QR Codes, orientação e margens. Se precisar, use **Gerar PDF** para salvar o documento conferido ou abra **Impressão e PDF** (Ctrl+P) para ajustar a impressão.

### 7. 🖨️ Configure a impressão

Selecione a impressora instalada no Windows e confira papel, orientação, resolução, páginas ou volumes e quantidade de cópias. O papel recomendado é **100 × 150 mm**, com escala **Tamanho real (100%)** e impressão em um lado, sem frente e verso.

Os ajustes de papel e escala podem ser personalizados conforme as opções e limites da impressora. Salve o perfil se desejar reutilizá-lo. Para outros tamanhos, confira cuidadosamente a prévia e faça uma prova física antes de imprimir um lote.

### 8. ✅ Confirme e finalize a expedição

Revise a impressão antes de confirmar o envio à impressora. Se houver aviso de falha, papel, conexão ou tampa, verifique a condição e a fila antes de reenviar.

Na primeira utilização, imprima uma página de teste e confira fisicamente a leitura dos códigos, a legibilidade e os dados. Depois da aprovação, imprima os volumes desejados, associe cada etiqueta ao pacote correspondente e siga a expedição.

### Checklist antes de despachar

- [ ] PDFs originais referentes ao mesmo lote.
- [ ] Rastreios e documentos associados corretamente, sem pendências nos volumes que serão enviados.
- [ ] Produtos, variações e quantidades conferidos quando a lista estiver selecionada.
- [ ] Prévia legível, papel e orientação corretos.
- [ ] Códigos conferidos na etiqueta física; etiquetas complementares junto dos respectivos pacotes.

Se precisar de ajuda, consulte o [manual](src/MANUAL.md), a Central de Ajuda do programa ou [abra um chamado](https://github.com/Bertoribeiro03/etiqloja/issues) sem expor dados pessoais de clientes.

> **Dica:** não é necessário instalar ferramentas de captura USB para imprimir. Para o monitoramento experimental da Tomate MDK-006, consulte a seção abaixo.

## 🖨️ Monitoramento de impressora — pesquisa própria do EtiqLoja

> [!IMPORTANT]
> Recurso experimental. A leitura avançada via USB foi validada somente em uma unidade da impressora térmica **Tomate MDK-006**. Não há homologação para outros modelos ou garantia de comportamento igual em todas as unidades.

O monitoramento nasceu de uma investigação prática do próprio projeto EtiqLoja. Foram comparadas as informações disponíveis no Windows com o comportamento real da impressora em testes controlados, incluindo os estados de tampa aberta, tampa fechada e desconexão. A partir dessas observações, desenvolvemos uma integração própria para apresentar o estado observado e avisos ao operador.

**Status do recurso:** em validação contínua. A detecção depende do dispositivo, driver e condições de conexão. Não é preciso instalar ferramentas de captura USB para o uso normal. Outros modelos podem fornecer apenas o estado reportado pelo Windows. Nenhuma leitura de status substitui a conferência física da impressão.

**Uma inovação desenvolvida no próprio EtiqLoja, em caráter experimental.** A pesquisa, a concepção da integração e o trabalho de implementação são próprios do projeto; não constituem alegação de patente registrada ou compatibilidade universal.

## ⚙️ Instalação

1. Acesse a [versão publicada](https://github.com/Bertoribeiro03/etiqloja/releases/tag/v7.0.1) e baixe o EXE.
2. Confira a integridade com o SHA-256 publicado no mesmo Release. O instalador atual não possui assinatura Authenticode; mantenha as proteções do Windows ativas.
3. Tenha o Microsoft Visual C++ v14 Redistributable x64 14.51.36247 ou superior da série 14. Se necessário, [obtenha o runtime oficial da Microsoft](https://aka.ms/vc14/vc_redist.x64.exe) separadamente.
4. Instale em Windows x64 com .NET Framework 4.8 e Windows Installer. Caso o .NET Framework ainda não esteja instalado, acesse o [download oficial do .NET Framework 4.8 (Microsoft)](https://dotnet.microsoft.com/pt-br/download/dotnet-framework/net48) e escolha **Runtime** (tempo de execução), não o pacote de desenvolvedor. Se a versão compatível já estiver instalada, não é necessário baixá-la novamente. Para OCR, confirme o recurso de idioma do Windows. Python já acompanha o programa.
5. Abra o EtiqLoja, importe os PDFs originais dos pedidos e confira a prévia e os códigos antes de imprimir.

[Guia completo de instalação, atualização e desinstalação](INSTALACAO.md).

## 🔒 Segurança, privacidade e limites

O EtiqLoja não emite notas fiscais, não valida automaticamente a situação fiscal dos pedidos e não substitui a conferência dos documentos oficiais. Para expedir, confirme dados, rastreios, margens, códigos e saída física.

A consulta manual de novas versões utiliza internet. Não envie documentos reais, CPF, endereços, rastreios ou chaves fiscais nos chamados públicos.

## 🛠️ Desenvolvimento

O projeto emprega Python, PySide6/Qt, PyMuPDF/MuPDF, Pillow, ZXing-C++ e APIs do Windows. Os scripts de construção, versões fixadas e testes sintéticos estão disponíveis no repositório. O pacote Windows não inclui as DLLs do Visual C++ Redistributable; o runtime é um pré-requisito externo. A distribuição 7.0.1 mantém a mitigação do ImageMath documentada no Release.

[Guia de desenvolvimento](DESENVOLVIMENTO.md) · [Fontes correspondentes](FONTES.md).

## 💡 Autoria, concepção e direitos do projeto

O EtiqLoja é um projeto independente, concebido a partir de uma necessidade real de expedição. A ideia original, a identidade própria, a organização da solução e a pesquisa que deu origem ao monitoramento experimental fazem parte da história de desenvolvimento do projeto.

© 2026 EtiqLoja. Os direitos autorais sobre os elementos próprios, na medida em que pertencem ao titular do projeto, são preservados. O código próprio é disponibilizado sob AGPL-3.0-only: qualquer pessoa pode usá-lo, estudá-lo, modificá-lo e redistribuí-lo nos termos dessa licença. A marca e as artes têm tratamento separado, e os componentes de terceiros mantêm os direitos e licenças de seus respectivos autores.

## 📚 Licenças e suporte

Código próprio sob [AGPL-3.0-only](src/LICENSE). Cada dependência conserva seus avisos e licença originais. A documentação e os arquivos de código-fonte correspondentes são disponibilizados gratuitamente.

[Licenças](src/LICENCAS.md) · [Créditos](src/assets/juridico/EtiqLoja_Creditos.md) · [Termos de uso](src/assets/juridico/EtiqLoja_Termos_de_Uso.md) · [Privacidade](src/assets/juridico/EtiqLoja_Politica_de_Privacidade.md)

**Contato:** etiqloja@gmail.com

---

<div align="center">

**📦 EtiqLoja · Da etiqueta à entrega 🚚**

</div>
