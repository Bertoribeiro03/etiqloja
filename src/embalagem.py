"""Regras de embalagem por volume. Sem acesso à interface, a arquivos ou ao driver."""
from dataclasses import replace


def agrupar(itens):
    """RN-01. A chamada recebe somente as linhas de uma lista já localizada."""
    grupos = {}
    for item in itens:
        if not item.nome.strip() or item.sku.strip() in ("", "-", "—"):
            raise ValueError("Produto ou SKU ausente.")
        if type(item.qtd) is not int or item.qtd <= 0:
            raise ValueError("Quantidade comercial inválida.")
        anterior = grupos.get(item.sku)
        if anterior is None:
            grupos[item.sku] = item
            continue
        if (item.identidade != anterior.identidade or item.confirmacao != anterior.confirmacao
                or not item.variacao.strip() or not item.tamanho.strip()):
            raise ValueError("Mesmo SKU com produtos ou variações incompatíveis ou incompletas.")
        grupos[item.sku] = replace(anterior, qtd=anterior.qtd + item.qtd)
    if not grupos:
        raise ValueError("Lista sem itens.")
    return list(grupos.values())


def admite_resumo(itens):
    """RN-02/03. O encaixe tipográfico ainda precisa ser aprovado."""
    return 1 <= len(itens) <= 2


def conferir_linhas(itens, tabelas):
    """RN-06. Reconstrói cada célula, inclusive quando uma descrição continua."""
    def compacto(s):
        return "".join(s.split())

    esperado = [(compacto(i.nome), compacto(i.sku), compacto(i.tamanho or "-"),
                 compacto(i.variacao or "-"), str(i.qtd)) for i in itens]
    obtido = []
    for tabela in tabelas:
        if not tabela.linhas:
            raise ValueError("Página de lista vazia.")
        for produto, tamanho, variacao, quantidade in tabela.linhas:
            if quantidade:
                obtido.append(["", "", "", "", ""])
            if not obtido:
                raise ValueError("Continuação de linha sem produto.")
            linha = obtido[-1]
            for s, negrito in produto:
                linha[int(negrito)] += compacto(s)
            for j, celula in enumerate((tamanho, variacao, quantidade), 2):
                linha[j] += "".join(compacto(s) for s, _ in celula)
    if esperado != [tuple(linha) for linha in obtido]:
        raise ValueError("Produto, SKU, variação ou quantidade divergente na paginação.")


def conferir_sequencia(paginas, validos):
    """RN-05. As posições são locais a cada volume e devem ser contíguas."""
    posicao = 0
    for volume, rastreio in enumerate(validos, 1):
        if posicao >= len(paginas) or paginas[posicao].total < 1:
            raise ValueError("Volume sem página principal.")
        total = paginas[posicao].total
        for ordem in range(1, total + 1):
            if posicao >= len(paginas):
                raise ValueError("Faltam páginas do volume.")
            p = paginas[posicao]
            if (p.rastreio, p.volume, p.ordem, p.total) != (rastreio, volume, ordem, total):
                raise ValueError("Sequência de páginas incompatível com o volume.")
            posicao += 1
    if posicao != len(paginas):
        raise ValueError("Página sem volume correspondente.")
