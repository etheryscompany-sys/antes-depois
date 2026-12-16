# Estilo ritmo

Tudo na batida da música: uma objeção entre aspas no alto do antes, a dose de cada área entrando numa pancada, e o depois em corte seco. Cerca de 8 s.

## O que precisa
- Um antes e um depois no mesmo ângulo. **Meio de lado fica melhor**; com mais de um ângulo, ele usa o mais de lado que tiver.
- Até 6 regiões com a dose de cada uma. Aparece só o número: "1 ml por lado" e "1 ml" viram "1,0".
- **A música.** Sem ela o vídeo sai num ritmo fixo e perde a graça: peça a faixa (arquivo ou gravação de tela) e rode `musica` antes do `plano`.

## Plano
```
plano <caso> --estilo ritmo --areas terco_medio,bigode_chines,mandibula,queixo --doses "terco_medio=1 ml por lado; bigode_chines=0,5 ml por lado; mandibula=1,5 ml por lado; queixo=1 ml" --final "@perfil"
```
Opcionais: `--gancho "…"` (a objeção; as aspas entram sozinhas, e `|` quebra a linha onde você quiser), `--virada B`.

## Conferir na prévia
- Cada número em cima da área certa, sem cobrir olho ou nariz, e sem dois números colados.
- A frase inteira, sem cobrir os olhos.

## Como é montado
1. **Antes (~3,7 s):** a frase e os números ficam parados na tela, e a foto desliza de leve, mudando de direção a cada batida. Cada dose entra seca numa pancada. Todas somem juntas pouco antes do depois, e o rosto fica limpo por um instante.
2. **Depois (~4,4 s):** corte seco na volta da música. Fica parado por 3 batidas, aproxima em 2 e recua em 3.

Nada entra com fade, nada escurece. O lugar de cada número é o ponto de onde sai a setinha nos outros estilos; na maçã e no bigode chinês, é o meio da área.
