# Estilo mapa

Mapa de tratamento: uma objeção abre o vídeo, a câmera visita cada região mostrando a área e a dose, e o depois é revelado no fim. Cerca de 30 s.

## O que precisa
- **Áreas e a dose de cada uma.** Só a pessoa sabe a dose; região sem dose entra sem texto. **Sem limite de regiões**: cada uma aparece separada, e o vídeo cresce junto. O Botox são pontinhos e a palavra na testa, com ou sem dose.
- O gancho tem padrão ("Drª, eu fiz … e não vi diferença..."); com `--procedimento-nome` ele cita o procedimento. A resposta padrão é "Deixa comigo!".
- Fica melhor com vídeo do antes e do depois, porque a abertura e o passeio ganham movimento. Com fotos também funciona.

## Plano
```
plano <caso> --estilo mapa --areas olheira,queixo --doses "olheira=0,5 ml por lado; queixo=1 ml" --final "@perfil"
```
Opcionais: `--gancho "…"`, `--resposta "…"`, `--procedimento-nome "preenchimento"`, `--revelacao iris` (o padrão é o corte seco). As regiões seguem a ordem em `--areas`. As doses são padronizadas sozinhas ("0.5 p/lado" vira "0,5 ml por lado").

## Conferir na prévia
Uma imagem por região (a dose legível, perto da área e fora dos olhos) e o lado a lado (nenhum rosto cortado).

## Como é montado
1. **Abertura (~3 s):** o antes com um zoom rápido, a objeção no alto e, em seguida, a resposta.
2. **Uma região por vez:** a câmera chega em 0,8 s e para; entram a área pintada (pulsando na batida), o contorno, as setas e a dose digitada. Segura ~1,2 s e some.
3. **Revelação:** volta ao rosto inteiro e corta para o depois na batida.
4. **Passeio pelo resultado:** uma região por batida.
5. **Fim (2,6 s):** antes e depois lado a lado, com o rosto completo dos dois e o @. Se a foto não cobrir a tela, sobra uma borda preta pequena: está certo.
