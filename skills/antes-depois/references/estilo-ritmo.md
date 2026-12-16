# Estilo ritmo

Tudo na batida da música: uma objeção entre aspas no alto do antes, a dose de cada área entrando numa pancada, e o depois em corte seco. De 12 a 16 s, conforme o número de regiões.

## O que precisa
- Um antes e um depois no mesmo ângulo. **Meio de lado fica melhor**; com mais de um ângulo, ele usa o mais de lado que tiver.
- Até 6 regiões com a dose de cada uma. Aparece só o número: "1 ml por lado" e "1 ml" viram "1,0".
- **A música.** Sem ela o vídeo sai num ritmo fixo e perde a graça: peça a faixa (arquivo ou gravação de tela) e rode `musica` antes do `plano`. Serve um trecho curto: se a faixa acabar antes do vídeo, compassos dela repetem, emendados na batida.

## Plano
```
plano <caso> --estilo ritmo --areas terco_medio,bigode_chines,mandibula,queixo --doses "terco_medio=1 ml por lado; bigode_chines=0,5 ml por lado; mandibula=1,5 ml por lado; queixo=1 ml" --final "@perfil"
```
Opcionais: `--gancho "…"` (a objeção; as aspas entram sozinhas, e `|` quebra a linha onde você quiser), `--virada B`, `--duracao 10` (o andamento inteiro muda junto, sempre na batida).

## Conferir na prévia
- Cada número em cima da área certa, no ângulo daquele rosto: malar no osso, abaixo do canto de fora do olho; bigode chinês em cima da dobra; marionete descendo do canto da boca; mandíbula no ângulo dela, abaixo da orelha; queixo no meio dele. Sem cobrir olho ou nariz, e sem dois números colados.
- A frase inteira, sem cobrir os olhos.

## Como é montado
1. **Antes (~8 s com 5 regiões):** a frase fica sozinha por 2 s; depois entra uma dose por segundo (a cada duas batidas), sempre seca, numa pancada que se ouve. A foto desliza de leve e muda de direção nas batidas; a frase e os números ficam parados. Com todas na tela, segura mais um pouco; elas somem juntas e o rosto fica limpo por um instante.
2. **Depois (~6,4 s):** corte seco na volta da música. Fica parado, aproxima e recua, 2 s cada.

Nada entra com fade, nada escurece. O lugar de cada número é o meio da área, medido pelos pontos do rosto e pela inclinação dele: muda sozinho do rosto de lado para o de frente.
