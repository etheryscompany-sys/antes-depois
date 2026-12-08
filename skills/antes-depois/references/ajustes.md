# Ajustes finos

Leia quando a pessoa pedir uma mudança que as opções do `plano` não resolvem, ou quando precisar mexer no desenho à mão.

## Mudar o plano
1. Prefira rodar `plano` de novo com outra opção (frases, áreas, doses, `--virada`, `--final nenhum`): ele recalcula tudo.
2. Para posição ou tempo de um item só, edite `_CLAUDE/plano.json` e rode `previa` e `video` de novo. Rodar `plano` outra vez apaga essas edições.
   - Textos: `letreiros` (linhas, `ini`, `fim`, `centro_topo`) ou, no estilo anotacoes, `anotacoes` (`texto_centro_topo`, `tracejado`).
   - Cenas: `segmentos` (`ini`, `fim` e `camera`, com `de` e `para` em centro x, centro y e zoom). Uma cena precisa começar onde a outra termina.
3. Para outro tamanho, rode `plano` com `--duracao 40` (segundos). Vale em todos os estilos: estica ou encolhe as cenas e mantém as transições e a batida.
4. Cada `video` sai com um número novo; os anteriores ficam guardados.

## Fotos trocadas ou ângulo errado
Rode `preparar` de novo com `--antes` e `--depois` corretos. Se só o ângulo saiu errado, grave `_CLAUDE/mapa.json` e repita: `{"antes-1.jpg": "perfil/antes"}` (ângulos: `frente`, `perfil` = ¾, `lado`).

## Letras
Cada texto tem letra, peso e tamanho definidos em `scripts/comum.py` (`FONTES`), medidos para ler bem no celular. A letra é a Quicksand; só as doses do estilo doses (Open Sans) e as frases dos estilos foco e cortina (EB Garamond) fogem dela. Se a pessoa pedir outra, mude ali (numa cópia da skill, se a pasta não deixar gravar).

## Onde não pode ter texto
Botões do Reels (direita, 48–86% da altura), usuário e legenda (abaixo de 82%), topo (acima de 9%), margem lateral de 6% (4% nas anotações). Nem em cima de olhos, nariz, boca ou queixo.

## Se algo falhar
`diagnostico` testa o ambiente inteiro (bibliotecas, detector de rosto, fontes e gravação do vídeo) e diz o que está faltando.
