# Dependências e distribuição · EtiqLoja 7.0.1

O [código próprio](LICENCA_ETIQLOJA.md) adota [AGPL-3.0-only](LICENSE). A verificação local conferiu os 13 pacotes de execução, inclusive transitivos, em [dependencias.json](dependencias.json) e [requirements.lock](requirements.lock). Os hashes referem-se aos artefatos de distribuição. Para reconstruir o binding ZXing, use o arquivo fonte e os hashes da seção distribuicao do inventário. Python, ferramentas e componentes do sistema aparecem em separado no inventário abaixo.

O [acervo](assets/juridico) inclui os termos e a política de privacidade, créditos e textos originais verificados por acervo.py. As referências comerciais do Qt são avisos fornecidos nos pacotes. Nenhuma licença comercial foi adquirida. O adaptador usa APIs do Windows e código próprio. Nenhuma DLL de fabricante acompanha a branch.

| Componente e versão instalada | Licença declarada e origem | Cuidados antes de distribuir |
|---|---|---|
| Python 3.15.3 x64 | [PSF License e componentes incluídos](https://docs.python.org/3/license.html) | Incluir os textos e créditos aplicáveis ao redistribuir o interpretador. Documentar alterações. |
| pip 26.3, só instalação | [MIT, projeto PyPA](https://github.com/pypa/pip/blob/main/LICENSE.txt) | Manter licença e copyright se empacotado. Revisar também as dependências embarcadas. |
| PyMuPDF 1.28.2 e núcleo MuPDF | [AGPLv3 ou comercial da Artifex](https://github.com/pymupdf/PyMuPDF) | Ponto crítico. Ver seção abaixo antes de qualquer entrega a terceiros. |
| PySide6 Essentials 6.12.1 e shiboken6 6.12.1 | [Qt for Python](https://doc.qt.io/qtforpython-6/licenses.html). Os metadados de ambos indicam LGPL-3.0-only ou GPL-2.0-only ou GPL-3.0-only | Identificar as bibliotecas Qt efetivamente carregadas, seus plugins, dependências nativas e licenças individuais. |
| Pillow 13.0.0 | [MIT-CMU, Python Pillow](https://github.com/python-pillow/Pillow/blob/main/LICENSE) | Preservar o texto integral e os créditos, incluindo os relativos ao PIL. Conferir codecs e bibliotecas do binário. |
| zxing-cpp 3.2.2 | [Apache-2.0, ZXing-C++](https://github.com/zxing-cpp/zxing-cpp) | Incluir [licença](https://www.apache.org/licenses/LICENSE-2.0), manter atribuições e NOTICE aplicável, marcar arquivos alterados. |
| typing_extensions 4.16.0 | [PSF-2.0](https://github.com/python/typing_extensions/blob/main/LICENSE) | Repassar licença e avisos da PSF. Registrar mudanças. |
| winrt-runtime 4.2.1 | [MIT, PyWinRT](https://github.com/pywinrt/pywinrt) | Incluir licença e avisos de copyright. |
| winrt-Windows.Foundation, winrt-Windows.Foundation.Collections, winrt-Windows.Globalization, winrt-Windows.Graphics.Imaging, winrt-Windows.Media.Ocr e winrt-Windows.Storage.Streams, todos na versão 4!10.0.28000.3231 | [MIT, projeções PyWinRT](https://github.com/pywinrt/pywinrt) | Preservar avisos dos seis pacotes. A licença dessas interfaces não autoriza redistribuir componentes do Windows. |
| OCR nativo e fontes do Windows | [Componente do sistema Microsoft](https://learn.microsoft.com/en-us/uwp/api/windows.media.ocr.ocrengine) | Usar o sistema instalado. Não empacotar arquivos de fonte, recursos de idioma ou bibliotecas da Microsoft sem revisar seus termos. |
| Poppler 26.11.0, apenas prova independente | [Projeto Poppler](https://poppler.freedesktop.org/), família GPL | Ferramenta externa do ambiente de desenvolvimento. Fora das dependências diárias. Se futuramente empacotada, examinar a licença da compilação, disponibilização de fontes e bibliotecas vinculadas. |

## Distribuição em código aberto

Aplicam-se a opção AGPLv3 para PyMuPDF e MuPDF e a opção LGPLv3 para as bibliotecas compartilhadas Qt, PySide e shiboken. O acervo inclui a LGPLv3 e a GPLv3, os avisos originais, as atribuições de componentes e o procedimento de substituição em Licencas_Terceiros/Atribuicoes/Qt-terceiros.txt. Os fontes correspondentes e scripts são fornecidos junto ao instalador. Os requisitos de integridade do empacotamento original não restringem a modificação das bibliotecas ou sua depuração.

## Inventário do pacote

Qt dinâmico com Core, Gui, Widgets, Svg, PrintSupport, plataformas Windows e offscreen, formatos de imagem e estilo Windows. O runtime CPython privado tem biblioteca padrão selecionada, sem pip, venv, Tk ou testes. Consulte o manifesto de arquivos e a relação de imports PE da preparação. Os módulos Python próprios ficam em app e workers. Nenhum compilador acompanha o instalador. C# compilado pelo csc local utiliza WPF e .NET Framework do próprio Windows. MSI e compressão CAB usam os serviços e ferramentas do Windows.
O [Visual C++ v14 x64](https://learn.microsoft.com/pt-br/cpp/windows/latest-supported-vc-redist/) é um pré-requisito externo. O instalador verifica a versão mínima 14.51.36247 e não distribui as DLLs do redistribuível. ZXing-C++ 3.2.2 foi compilado do pacote de fontes oficial sem alterações com LLVM-MinGW UCRT e nanobind. A extensão utiliza a ABI estável Python e o UCRT do Windows. Os avisos dos componentes vinculados constam em Licenças e créditos e em juridico/Licencas_Terceiros/Bibliotecas/zxing-cpp-3.2.2/licenses/AVISOS.txt. A roda PyPI de desenvolvimento não é distribuída.

Os avisos adicionais do CPython, de seus componentes nativos, dos codecs e do MuPDF estão em Licencas_Terceiros/Atribuicoes. As quatro artes são distribuídas com autorização do titular. Isso não transfere a marca nem constitui parecer jurídico.

## Segurança da dependência Pillow
O instalador 7.0.1 revisado mantém o Pillow 13.0.0 e seus avisos originais. Exclui da distribuição PIL/ImageMath.py e PIL/_imagingmath.cp315-win_amd64.pyd como mitigação da [CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9). A roda completa de desenvolvimento permanece afetada. Quando houver versão corrigida, revisar a exclusão, os hashes e os testes antes de atualizar.
