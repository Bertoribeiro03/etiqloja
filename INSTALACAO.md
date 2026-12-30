# Instalação e atualização — EtiqLoja V7

Guia de instalação, atualização e manutenção da versão 7.0.1.

## Requisitos
Microsoft Visual C++ v14 Redistributable **x64**, versão 14.51.36247 ou superior da série 14, instalado no Windows. Se necessário, obtenha o [runtime oficial da Microsoft](https://aka.ms/vc14/vc_redist.x64.exe), verifique o fornecedor e leia os termos antes de instalar. Abra o assistente novamente. O EtiqLoja não instala esse componente. Para uso offline, prepare o computador antes.

Windows x64, .NET Framework 4.8, Windows Installer, recurso de OCR do idioma do perfil e uma impressora compatível quando for imprimir. O runtime Python acompanha o pacote; não é necessária instalação separada para uso normal.

## Instalar pela primeira vez
1. Obtenha o instalador no Release estável correspondente, disponível. Confira nome, versão, hash SHA-256 e status de assinatura divulgados. Não ignore avisos de segurança nem desative SmartScreen ou antivírus.
2. Com uma conta Windows autorizada, abra o instalador. Leia os termos e a política; os registros de aceite e ciência são separados e não condicionam os direitos da AGPL. Confira local de instalação e solicitação de elevação do Windows.
3. Mantenha a instalação em Program Files\EtiqLoja, com dados em perfil de usuário separado. Confira o atalho e a versão em Sobre.
4. Faça a primeira importação com arquivos sintéticos; confira prévia, margens e códigos. Não encaminhe provas para expedição.

## Atualizar ou reparar
Feche o EtiqLoja e mantenha cópia privada dos dados. Em Configurações, use Verificar atualizações. Se houver versão nova estável, abra o Release e baixe manualmente o pacote correspondente. Sem Release público, falha de conexão ou acesso, não há confirmação de atualização. A instalação não é automática. Execute o pacote posterior verificado; não faça downgrade. A atualização deve preservar o perfil, histórico e preferências. Os caminhos V6 permanecem por compatibilidade: %LOCALAPPDATA%\EtiqLoja\V6 e Documentos\EtiqLoja\V6. Se falhar, confira a versão instalada antes de reparar; não apague dados.

## Desinstalar
Use Aplicativos instalados do Windows. A preservação dos dados é a opção padrão. Exclusão seletiva requer confirmação; PDFs externos e fontes importadas não devem ser removidos por padrão.

## Integridade e suporte
Compare o SHA-256 e tamanho com os dados do Release que disponibiliza o arquivo. Se não coincidirem, não execute o pacote. O aplicativo pode ser distribuído com ou sem assinatura digital, conforme o status informado no Release; a ausência de assinatura não deve ser contornada desativando mecanismos de segurança. Dúvidas: etiqloja@gmail.com.