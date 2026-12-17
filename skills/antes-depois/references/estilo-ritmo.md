# Estilo ritmo

Tudo na batida da música: uma objeção entre aspas no alto do antes, a dose de cada área entrando numa pancada, e o depois em corte seco. Cerca de 12 s, conforme o número de regiões e o tamanho da faixa.

## O que precisa
- Um antes e um depois no mesmo ângulo. **Meio de lado fica melhor** para as doses. Com mais ângulos, os **outros depois entram no fim**, um atrás do outro: peça as fotos de frente e de lado também.
- Até 6 regiões com a dose de cada uma. Aparece só o número: "1 ml por lado" e "1 ml" viram "1,0".
- **A música.** Sem ela o vídeo sai num ritmo fixo e perde a graça: peça a faixa (arquivo ou gravação de tela) e rode `musica` antes do `plano`. **Ela nunca é cortada nem repetida:** toca uma vez, seguida. Peça 15 s ou mais; se a faixa for mais curta, o vídeo fica do tamanho dela e as doses entram mais depressa (o `plano` avisa: diga isso à pessoa numa linha e ofereça usar um trecho maior).

## Plano
```
plano <caso> --estilo ritmo --areas terco_medio,bigode_chines,mandibula,queixo --doses "terco_medio=1 ml por lado; bigode_chines=0,5 ml por lado; mandibula=1,5 ml por lado; queixo=1 ml" --final "@perfil"
```
Opcionais: `--gancho "…"` (a objeção; as aspas entram sozinhas, e `|` quebra a linha onde você quiser), `--virada B` (ou os segundos da faixa em que o refrão entra, como `--virada 21.1`), `--duracao 10` (o andamento inteiro muda junto, sempre na batida).

## Conferir na prévia
- Cada número em cima da área certa, no ângulo daquele rosto: malar no osso, abaixo do canto de fora do olho; bigode chinês em cima da dobra; marionete descendo do canto da boca; mandíbula no ângulo dela, abaixo da orelha; queixo no meio dele. Sem cobrir olho ou nariz, e sem dois números colados.
- A frase inteira, sem cobrir os olhos.
- **O depois na entrada do refrão.** O `plano` mostra em que segundo da faixa ele caiu: some "a música começa em" com "depois em". Se a pessoa souber onde o refrão entra, ou se não bater, refaça com `--virada` e os segundos.

## Como é montado
1. **Antes (~8 s com 5 regiões):** a frase fica sozinha por 2 s; depois entra uma dose a cada duas batidas (uma por batida, se a faixa for curta), sempre seca e com o mesmo espaço entre elas. A foto, a frase e os números ficam parados. Com todas na tela, segura mais um pouco; elas somem juntas e o rosto fica limpo por um instante (numa faixa curta, ficam até o depois).
2. **Depois (~4 s):** corte seco **na entrada do refrão**; a foto aproxima bem devagar (1,4% por segundo), sem voltar. Havendo outros ângulos, os depois deles entram em seguida, em corte seco, dividindo o tempo por igual em batidas fortes (2 s cada, ou 1 s se a faixa for curta). O que não couber fica de fora, e o `plano` avisa.

O antes fica parado, nada entra com fade, nada escurece. O lugar de cada número é o meio da área, medido pelos pontos do rosto e pela inclinação dele: muda sozinho do rosto de lado para o de frente.
