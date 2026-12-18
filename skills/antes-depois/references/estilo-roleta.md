# Estilo roleta

O antes e o depois se alternam em corte seco, muito rápido no começo e cada vez mais devagar, até parar no depois, como uma roleta. Cerca de 6 s.

## O que precisa
- Um antes e um depois **de frente**, com a mesma expressão (os dois sérios ou os dois sorrindo). **Não usa áreas: não pergunte.** Se houver mais de um par de frente, escolha o de pose mais parecida: é a troca que mostra o resultado.
- **A música.** O estilo foi feito para o som de uma roleta desacelerando: peça o arquivo ou uma gravação de tela com ele e rode `musica` antes do `plano`. A faixa toca uma vez, inteira, e cada estalo vira uma troca. Também funciona com música comum (as trocas seguem a batida e o depois cai no momento alto) e sem música (tempo fixo).
- Uma frase curta, em duas linhas. Já vem pronta: "Rejuvenescer sem mudar quem você é".

## Plano
```
plano <caso> --estilo roleta --final "@perfil"
```
Opcionais: `--gancho "…"` (`|` quebra a linha onde você quiser), `--virada B` (só com música comum), `--duracao 8` (muda só o tempo parado no depois, e a faixa precisa ter esse tamanho).

A frase não pode prometer resultado, tempo nem idade ("15 anos mais jovem em 1 hora", não). Se a pessoa pedir uma assim, avise numa linha e sugira outra.

## Conferir na prévia
- **Os dois juntos:** na sobreposição, olhos, nariz e boca aparecem uma vez só. Se aparecerem em dobro, a pose das fotos é diferente: peça outro par.
- A frase embaixo do queixo, sem encostar nele.
- O `plano` diz que som achou: "roleta", "batida" ou "sem música". Se a faixa é de roleta e saiu "batida", a gravação está com barulho ou cortada: peça o arquivo.
- Se a prévia avisar que a troca pisca demais, diga numa linha que pode incomodar quem é sensível a luz piscando.

## Como é montado
1. **Giro (~1 s):** cada foto fica 2 quadros, 15 trocas por segundo.
2. **Desacelera (~4,5 s):** uma troca por estalo, e o espaço entre elas só cresce, até meio segundo.
3. **Para no depois**, no último estalo que ainda deixa ver o resultado. Se a faixa continuar, ele fica mais tempo e aproxima bem devagar.

As fotos ficam paradas e do mesmo tamanho, com os olhos no mesmo ponto da tela. A frase não some nem se mexe. Nada entra com fade, nada escurece.
