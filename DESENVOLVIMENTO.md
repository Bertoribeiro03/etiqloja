# Desenvolvimento e construção — EtiqLoja V7

Instruções de desenvolvimento e construção da versão 7.0.1.

## Estrutura

- src/: aplicativo Python, interface, motor de documentos, recursos, dependências fixadas e testes de aplicação.
- src/assets/juridico/: termos, política, créditos e avisos de terceiros.
- scripts/: montagem do runtime, verificação de insumos, geração MSI e compilação do assistente.
- instalador/: código C# e interface do instalador Windows.
- testes/: testes do pacote e instalador com dados sintéticos.
- build/, entrega/, evidencias/: saídas de construção, instalador e registros produzidos localmente; não publicar dados reais.

## Ambiente
Use Windows x64, Python na versão especificada no inventário, ambiente virtual dedicado, .NET Framework 4.8 e Windows Installer. Instale somente as dependências de versões e hashes registrados em src/requirements.lock e src/dependencias.json, provenientes de fontes oficiais. O ambiente de desenvolvimento privado já tem um ambiente virtual; não confundir com requisito para o usuário final. Não altere as versões sem revisar compatibilidade.

Os scripts são executados com o Python do ambiente virtual, a partir da raiz do projeto de distribuição. Sempre que recursos legais ou de aplicação forem modificados, atualize as referências de integridade do acervo e o inventário de insumos, revisando o conteúdo antes da construção. Utilize uma pasta build nova. O script scripts/build.py constrói localmente, sem executar a instalação ou solicitar UAC. A pasta existente só pode ser reutilizada na forma documentada pelo script, após verificação. Não usar -O, que desativa as verificações.

Exemplos de comandos (ambiente virtual já ativado):

```powershell
python scripts/zxing_build.py
python scripts/build.py
python testes/entrada.py
```

O primeiro comando usa a pasta isolada preparacao-vc e requer rede na primeira preparação. Compila apenas ZXing-C++ 3.2.2 do sdist oficial com LLVM-MinGW UCRT, CMake, Ninja e nanobind fixados por SHA-256, sem instalar ferramentas no sistema. O vínculo estático aqui é da biblioteca C++ do LLVM. A extensão usa dinamicamente python3.dll e o UCRT do Windows. O pacote final não usa a roda PyPI do ZXing reservada ao desenvolvimento. Compare o hash da roda gerada com distribuicao em src/dependencias.json. Se houver divergência, examine as ferramentas, o ambiente e os imports antes de qualquer alteração dos hashes. O segundo comando verifica todos os insumos e constrói o MSI e o assistente. Use o Visual C++ v14 x64 conforme [instalação](INSTALACAO.md).

O terceiro comando utiliza a imagem isolada build/imagem e uma amostra PDF sintética temporária; não encaminha expedição real. O script testes/test_v6.py contém testes de pacote e instalador; executar conforme os pré-requisitos e isolamento definidos no código. Não execute programas de instalação no Windows principal sem autorização apropriada.

Antes de divulgar, confirmar testes, conteúdo do pacote, hash SHA-256, versão, commit, assinatura, avisos de terceiros, fontes correspondentes e instruções de construção. Os dados de integridade do pacote publicado constam no Release correspondente.
