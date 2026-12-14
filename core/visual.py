"""Cores e emojis usados na interface. Só apresentação: nada disso vai para o banco."""

INVERNADAS = {
    "Dente de Leite": ("🍼", "pink"),
    "Pré Mirim": ("🐣", "orange"),
    "Mirim": ("⭐", "yellow"),
    "Juvenil": ("🌱", "lime"),
    "Adulta": ("🐎", "sky"),
    "Veterana": ("🌳", "violet"),
    "Xiru": ("🧉", "amber"),
}
INVERNADA_PADRAO = ("💃", "emerald")

# Classes completas por cor: o Tailwind gera só as classes que aparecem escritas.
CORES = {
    "pink": "bg-pink-100 text-pink-700 ring-pink-200",
    "orange": "bg-orange-100 text-orange-700 ring-orange-200",
    "yellow": "bg-yellow-100 text-yellow-800 ring-yellow-200",
    "lime": "bg-lime-100 text-lime-800 ring-lime-200",
    "sky": "bg-sky-100 text-sky-700 ring-sky-200",
    "violet": "bg-violet-100 text-violet-700 ring-violet-200",
    "amber": "bg-amber-100 text-amber-800 ring-amber-200",
    "emerald": "bg-emerald-100 text-emerald-700 ring-emerald-200",
    "rose": "bg-rose-100 text-rose-700 ring-rose-200",
    "teal": "bg-teal-100 text-teal-700 ring-teal-200",
    "indigo": "bg-indigo-100 text-indigo-700 ring-indigo-200",
    "fuchsia": "bg-fuchsia-100 text-fuchsia-700 ring-fuchsia-200",
}

AVATARES = [
    "pink",
    "orange",
    "yellow",
    "lime",
    "sky",
    "violet",
    "teal",
    "rose",
    "indigo",
    "fuchsia",
]

NAVEGACAO = [
    {"nome": "Painel", "emoji": "🏠", "url": "core:painel", "secao": "core", "cor": "emerald"},
    {"nome": "Pessoas", "emoji": "🤠", "url": "cadastro:lista", "secao": "cadastro", "cor": "sky"},
    {"nome": "Ensaios", "emoji": "💃", "url": "ensaios:lista", "secao": "ensaios", "cor": "pink"},
    {
        "nome": "Mensalidades",
        "emoji": "💰",
        "url": "mensalidades:lista",
        "secao": "mensalidades",
        "cor": "yellow",
    },
    {
        "nome": "Cobranças",
        "emoji": "🧾",
        "url": "cobrancas:lista",
        "secao": "cobrancas",
        "cor": "orange",
    },
    {"nome": "Caixas", "emoji": "🏦", "url": "caixas:lista", "secao": "caixas", "cor": "indigo"},
    {"nome": "Eventos", "emoji": "🎉", "url": "eventos:lista", "secao": "eventos", "cor": "violet"},
    {
        "nome": "Coreografias",
        "emoji": "🎶",
        "url": "coreografias:lista",
        "secao": "coreografias",
        "cor": "fuchsia",
    },
    {"nome": "Pilchas", "emoji": "👗", "url": "acervo:lista", "secao": "acervo", "cor": "rose"},
    {
        "nome": "Configurações",
        "emoji": "⚙️",
        "url": "core:configuracoes",
        "secao": "configuracoes",
        "cor": "teal",
    },
]


def estilo_invernada(descricao: str) -> tuple[str, str]:
    emoji, cor = INVERNADAS.get(descricao, INVERNADA_PADRAO)
    return emoji, CORES[cor]
