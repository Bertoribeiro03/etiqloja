# Manual do usuário — EtiqLoja V7

Guia de utilização da versão 7.0.1.

## Fluxo de expedição
1. Importe os PDFs de etiqueta de transporte e lista de embalagem, e o DANFE simplificado. Confira rastreios, quantidades, SKU e documentos associados.
2. Analise as pendências: arquivos duplicados, incompletos, divergências ou códigos ilegíveis não devem ser aprovados por suposição. Se houver dúvida, corrija na origem.
3. Escolha o modo desejado. No unificado, cada volume mantém a etiqueta de transporte com DANFE e, se couber com segurança, a lista; quando há três ou mais linhas distintas ou falta de espaço, a lista inteira segue em página complementar. Em Separar, envio e DANFE usam folhas individuais em retrato de 100 × 150 mm; embalagem permanece em página própria.
4. Navegue pela prévia, confira todas as páginas, proporções, área útil, margens, orientação e legibilidade dos códigos. Gere o PDF se precisar. Não use amostras fictícias para despachar.
5. Se for imprimir, escolha impressora, papel 100 × 150 mm, escala 100%, orientação adequada ao modo, simplex e número de cópias. Selecione volume ou página conforme a necessidade. Confira a revisão antes de confirmar. Mudanças relevantes invalidam a revisão; em caso de falha, confira fila e papel antes de reenviar.

## Indicador e monitoramento
O cartão centralizado mostra o ícone térmico fixo, o nome da impressora detectada, o estado real e o horário da última leitura quando disponíveis. A leitura continua em segundo plano enquanto o aplicativo estiver aberto. Em caso de tampa aberta, feche normalmente e aguarde nova observação. Desconexão ou estado indisponível não equivale a tampa aberta; confira conexão, fila, porta e utilitários. Não force reimpressão. O diagnóstico avançado MDK-006 utiliza comunicação USB autorizada, com fila livre, associação de dispositivo adequada e recuperação após falha; outras impressoras podem oferecer apenas dados do Windows. As leituras não garantem impressão física nem cobrem todos os defeitos do equipamento. 

## Histórico, diagnóstico e ajuda
A área Histórico registra decisões e atividades locais. A Central de Ajuda reúne erros, avisos e códigos externos conhecidos, com descrição da condição, nível e orientação para resolução; consulte-a antes de repetir operação. A Central de Diagnóstico permite filtrar por data, nível, módulo, código, categoria e texto. Use evidências sintéticas ou redigidas ao pedir suporte.

## Atualizações
Em Configurações → Verificar atualizações, consulte manualmente a última versão estável no GitHub. A aplicação não baixa nem instala sozinha. Se houver erro de rede ou ausência de Release, tente posteriormente; isso não significa que esteja atualizada.

## Dados locais
%LOCALAPPDATA%\EtiqLoja\V6 guarda o perfil; Documentos\EtiqLoja\V6 guarda saídas padrão, inclusive PDFs, calibração e reimpressões. O nome V6 é mantido para compatibilidade. Feche o aplicativo antes de copiar ou restaurar perfil. Proteja arquivos, permissões, backups e registros. O histórico, logs e PDFs têm finalidades distintas; limpar diagnóstico não elimina documentos de origem nem saídas. O suporte é etiqloja@gmail.com. Nunca envie PDFs reais, chaves fiscais ou dados pessoais de compradores.
