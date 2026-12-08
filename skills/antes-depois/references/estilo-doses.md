# Estilo doses

As doses aparecem em cima de cada área do rosto inteiro, e o depois entra no momento alto da música. Cerca de 25 s.

## O que precisa
- O antes **de frente**. O ¾, se houver, entra depois.
- **As áreas e a dose de cada uma.** "Por lado" faz a dose aparecer dos dois lados ("olheira=0,5 ml por lado"); sem isso, uma quantidade aparece uma vez só. Um nome no lugar da dose também vale ("labios=Hidratação", sem marca) e vai nos dois lados.
- **Até 6 regiões.** `botox` vira a palavra "Botox" na testa, e não precisa de dose ("botox=20 UI" mostra "Botox 20 UI"). Se ela der uma dose para cada ponto, use glabela, testa e pés de galinha separados.

## Plano
```
plano <caso> --estilo doses --areas botox,olheira,queixo --doses "olheira=0,5 ml por lado; queixo=1 ml" --final "@clinica"
```
Opcional: `--virada B` para o depois cair em outro momento da música (veja `_CLAUDE/folha_musica.png`).

## Conferir na prévia
Todas as doses legíveis e em cima da área certa, e cada cena depois do corte.

## Como é montado
1. **Antes de frente (~5 s):** aproxima devagar.
2. **Doses:** o quadro para e elas entram uma a uma (os pares juntos), de cima para baixo, na batida. Seguram ~2,6 s.
3. **Depois de frente (~5 s):** corte seco no momento alto da música.
4. **¾:** antes (~3 s) e depois (~5 s), em cortes secos.
5. **Close do depois (~2,6 s)**, com o @.

A imagem não escurece atrás das doses: o contraste vem de uma sombra pequena nas letras. A câmera faz um movimento suave por cena e nunca mostra a borda da foto.
