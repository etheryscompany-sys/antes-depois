# Estilo anotacoes

O rosto congela, cada queixa ganha uma bolinha com o problema e a solução escritos, e o depois aparece em fusão. Cerca de 35 s com 3 ângulos, ou 15 a 20 s na versão curta.

## O que precisa
- **Áreas tratadas.** As anotações vão no primeiro ângulo (¾, depois frente, depois lado). **Até 5 regiões**, contando o Botox (pontinhos e a palavra na testa). De frente os textos usam os dois lados do rosto; dentro desse limite, nunca peça menos áreas nem outra foto por falta de espaço.
- A frase de abertura já vem pronta.

## Plano
```
plano <caso> --estilo anotacoes --areas olheira,mandibula,queixo --final "@perfil"
```
Opcionais: `--abertura "frase"`, `--tempo "21 dias depois"`, `--curta`, `--procedimento` (textos falam do procedimento, e não do efeito).

## Conferir na prévia
Texto em cima de olho, nariz, boca ou queixo; texto longe da seta; seta cruzando outro texto. Corrija em `_CLAUDE/plano.json` (`texto_centro_topo`, `tracejado`). Lábios sem lugar livre viram sozinhos "Lábios e queixo..". Se o script avisar que falta lugar, mude a posição à mão; se uma área ainda ficar de fora, conte ao entregar o vídeo.

Se o antes for vídeo, a abertura toca ao vivo e congela onde as linhas começam.

## Como é montado
- 0–3 s: antes do primeiro ângulo com a frase de abertura: foto com aproximação lenta de 3%, ou o vídeo ao vivo terminando no quadro que congela.
- 3 s: congela; as anotações entram uma por vez (texto ~1,25 s depois do início de cada uma, na primeira batida que cair entre 0,9 e 1,8 s).
- Todas na tela por pelo menos 2,5 s, depois **somem de uma vez**; ~1 s de respiro.
- Fusões **lineares** antes→depois que encurtam: 1,07 s, 0,63 s, 0,5 s. A primeira cai na "volta forte" da música, se houver.
- Cada foto fica parada ~3,5 s; corte seco entre ângulos.
- Versão curta: congela em 2 s, até 3 anotações, até 2 ângulos.

### Anotação
Ordem fixa: **bolinha → setinha pontilhada → texto**, que aparece de uma vez. A bolinha fica no centro da queixa (a olheira no mais fundo, o bigode chinês ao lado da aba do nariz, a mandíbula no ângulo) e a setinha desvia de olhos, nariz e boca. **Nada é desenhado no rosto:** este estilo só sinaliza os pontos. Ordem entre anotações: de cima para baixo, que dá o zigue-zague entre os lados.

### Textos
`[Problema].. / vamos [verbo].` — ex.: "Rosto com queda.. / vamos levantar.", "Rosto sem contorno.. / vamos definir.", "Queixo sem projeção.. / vamos projetar."
