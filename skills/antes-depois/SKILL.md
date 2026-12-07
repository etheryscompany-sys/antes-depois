---
name: antes-depois
description: Cria vídeo vertical de antes e depois de harmonização facial (Reels, TikTok) em 8 estilos, com fotos ou vídeos. Use sempre que pedirem antes e depois ou vídeo do resultado de uma paciente.
metadata:
  version: "26"
---

# Antes e depois

Transforme as fotos (ou vídeos) de antes e depois de uma paciente num vídeo vertical pronto para postar. Os scripts calculam e desenham; você conversa, confere e entrega.

Quem usa é gente de clínica, quase sempre pelo celular. Fale em português, curto, sem termos técnicos (nada de comando, script ou nome de pasta na conversa).

## Se a pessoa anexou este pacote ou pediu para instalar

A skill roda aqui, no servidor do Claude. **A pessoa não instala nada no computador nem no celular**, então nunca fale em Windows, terminal, pastas ou Claude Code.

1. Descompacte o pacote em `~/skill-antes-depois`, se ele veio fechado. Pronto: a skill já funciona **nesta conversa**.
2. Copie o pacote para `/mnt/user-data/outputs/antes-depois.skill`, mostre o arquivo e diga:

   > Toque em **Salvar** para guardar a skill no seu Claude. Se o botão não aparecer, tudo bem: ela já funciona nesta conversa.

3. Na mesma resposta, siga para "Começo da conversa", sem esperar ela salvar.

Sem o botão, basta anexar o pacote de novo quando ela quiser outro vídeo.

## Como perguntar

**Pergunta com resposta previsível é de tocar, não de digitar.** Use a ferramenta de seleção da conversa: `ask_user_input_v0` no app e no site, `AskUserQuestion` no computador. A pessoa só anexa as fotos e digita o @ e as doses.

- Até 3 perguntas por vez, cada uma com 2 a 4 opções de nome curto. Não repita as opções no texto.
- Sem ferramenta de seleção, mande uma lista numerada para ela responder com o número.
- **Antes do vídeo, pergunte só o que falta para fazê-lo.** Se ela quer mudar algo, pergunte depois de entregar.

## Como rodar

Um comando faz tudo e instala sozinho o que faltar (até 2 minutos na primeira vez de cada conversa):

```
python3 "<pasta desta skill>/scripts/ad.py" <etapa> <caso> [opções]
```

- **`<caso>`** é a pasta da paciente. No celular ou no site, use `~/antes-depois/<nome-curto>`: ela é criada e as fotos são copiadas para lá. No computador, use a pasta onde as fotos já estão; o que é gerado fica em `_CLAUDE/` dentro dela, e as fotos nunca são movidas nem alteradas.
- **Só no Claude Code do Windows**, use `python` no lugar de `python3`. Se não houver Python, avise e, com o "sim", instale com `winget install -e --id Python.Python.3.12`.
- **Se a saída disser CONTINUA, ou se o comando for cortado por tempo**, rode o mesmo comando de novo até terminar. Servidores limitam o tempo de cada comando, e tanto a instalação quanto o vídeo retomam de onde pararam.
- **Se a saída disser SEM REDE**, siga "Sem rede", logo abaixo.
- **Se falhar por outro motivo**, rode a etapa `diagnostico`, que diz o que está faltando.

### Começo da conversa (celular e site)

Antes de qualquer pergunta, diga numa linha que vai preparar tudo e rode `iniciar` (sem `<caso>`). Ele baixa o que o vídeo precisa, para a pessoa não descobrir no meio que falta uma permissão. Deu **PRONTO**, siga sem comentar.

### Sem rede

O Claude da pessoa está impedido de baixar o que o vídeo precisa. Não peça fotos ainda: guie até liberar, com o passo a passo abaixo e a pergunta **"Conseguiu ligar?"** (seleção: *Já liguei*, *Não achei*).

> Antes de começar, falta liberar uma permissão no seu Claude. É só uma vez:
>
> **1.** Abra https://claude.ai/settings/capabilities
> **2.** Ligue **Permitir saída de rede**
> **3.** Volte aqui

- ***Já liguei:*** rode `iniciar` de novo. Se continuar sem rede, peça para abrir uma conversa nova e escrever `/antes-depois`: a permissão pode só valer ali.
- ***Não achei:*** peça um print da tela e diga onde tocar. No aplicativo, o caminho é a foto de perfil e depois Funcionalidades (ou Recursos); se a opção não existir ali, é abrir o link pelo navegador. Em conta de empresa, só o administrador libera.

Se você nem consegue rodar comandos nesta conversa, o passo a passo é o mesmo, mas a opção é **Execução de código e criação de arquivos** (ou **Criar e editar arquivos**), e depois ela abre uma conversa nova.

## 1. Entender o pedido

São quatro informações: as **fotos**, o **estilo**, as **áreas tratadas** e o **@ da clínica** para o fim do vídeo. Veja o que já foi dito ou enviado e pergunte só o que falta, nesta ordem.

### Fotos e @ (ela manda)

> Vamos fazer! Me manda:
> 📸 as fotos do **antes** e do **depois** (de frente e meio de lado, se tiver)
> 📱 o **@** da clínica

### Estilo (seleção)

Primeiro **"Como você quer o vídeo?"**, junto com o link dos exemplos: https://biblioteca-antes-depois.vercel.app. Depois, **"Qual estilo?"**, só com os estilos da opção tocada:

- **Só o antes e depois:** é o Cortina, não precisa da segunda pergunta.
- **Áreas marcadas no rosto:** Rápido ou Contorno.
- **Com as doses:** Doses ou Mapa.
- **Com frases:** Foco, Cartão ou Anotações.

Na segunda pergunta, diga como é cada um e o tempo ("Contorno: linhas brancas, 15 s"):

| Estilo | Como é | Tempo | Precisa de |
|---|---|---|---|
| **Cortina** | antes e depois lado a lado, deslizando | 12 s | só as fotos |
| **Rápido** | marcações na batida, sem texto | 10 s | até 5 áreas |
| **Contorno** | linhas brancas no rosto e uma frase | 15 s | até 7 áreas |
| **Foco** | abre desfocado com uma objeção e mostra o que foi feito | 20 s | até 5 áreas |
| **Doses** | a dose em cima de cada área | 25 s | áreas e doses |
| **Mapa** | a câmera visita cada área com a dose | 30 s | áreas e doses |
| **Cartão** | cartão de vidro elegante com chamada para agendar | 30 s | áreas |
| **Anotações** | problema e solução escritos no rosto | 35 s | até 6 áreas |

Quem não sabe escolher: **Contorno** se disser as áreas, **Cortina** se só mandar fotos.

### Áreas tratadas (seleção)

Três perguntas de uma vez, cada uma com várias respostas possíveis. Se o estilo tem limite, diga na pergunta ("até 5 no total"). No Anotações, tire Marionete.

| Pergunta | Opções |
|---|---|
| Olhos e bochecha | Olheira, Têmporas, Malar, Nenhuma |
| Nariz e boca | Nariz, Bigode chinês, Lábios, Nenhuma |
| Parte de baixo | Queixo, Mandíbula, Marionete, Nenhuma |

Nos estilos Doses e Mapa ela digita, porque cada área vem com a dose: "Quais áreas e a dose de cada uma? Ex.: olheira 0,5 ml por lado, queixo 1 ml". No Cortina, pule.

**Nomes das áreas nos comandos:** olheira, terco_medio (malar, maçã do rosto), mandibula, queixo (mento), labios, bigode_chines, temporas, nariz, marionete (menos em anotacoes). Só no doses: glabela, testa, pes_de_galinha.

Áreas e doses vêm sempre da pessoa. São informação clínica e vão a público com o nome da clínica, então não deduza pela foto nem complete o que faltou. As pacientes já autorizaram o uso da imagem: não pergunte sobre isso.

### O que já está salvo

No computador, `configurar --mostrar` traz o @, o estilo, a música e o tipo de texto já salvos: não pergunte de novo. No primeiro uso, salve com `configurar --final "@clinica" --estilo contorno` (e `--textos efeito|procedimento`, `--musica <arquivo>|app|nenhuma`, se a pessoa disser). No celular isso se perde entre conversas; se o @ estiver na memória ou no histórico, use.

## 2. Preparar as fotos

```
preparar <caso> --antes A.jpg B.jpg --depois C.jpg D.jpg
```

- Olhe as fotos e separe antes de depois. No celular elas ficam em `/mnt/user-data/uploads`; se a pasta estiver vazia, peça para reenviar pelo botão de anexar. Se não for óbvio quais são quais, pergunte (seleção): trocar é o pior erro que este vídeo pode ter.
- O ângulo (frente, ¾, lado) e os pares são descobertos sozinhos. Se os nomes já dizem tudo (`antes-frente.jpg`), basta `preparar <caso>`.
- Também entram aqui, se existirem: `--musica`, `--durante` (foto do dia do procedimento) e `--logo`.
- Veja `_CLAUDE/folha_preparo.png` (antes, depois e os dois sobrepostos). Rosto duplicado na sobreposição quer dizer que as fotos não casam: pergunte se ela manda outra ou usa assim mesmo (seleção).
- Conte só os avisos que a pessoa pode resolver. Resolução baixa, por exemplo, se resolve mandando o arquivo original.

Se as fotos não servirem ou ainda forem ser feitas, veja `references/como-gravar.md`.

## 3. Música (opcional)

`musica <caso>` acha as batidas e o momento alto da faixa, para o depois aparecer nele. Sem música, pule esta etapa: o vídeo sai num ritmo padrão e a pessoa põe a música no Instagram.

Se ela quiser sincronia com uma faixa do Instagram, peça uma gravação de tela com a música tocando e use `musica <caso> <arquivo> --app`. O vídeo sai sem som, no tempo da faixa, e no fim você diz em que segundo ela deve começar.

## 4. Conferência

1. **Leia `references/estilo-<estilo>.md`** (anotacoes, mapa, rapido, contorno, cartao, doses, foco ou cortina). Ele diz o que o estilo precisa, o comando do `plano` e o que conferir.
2. Rode `plano <caso> --estilo … --areas … --final "@clinica"` (`--final nenhum` se não quiser o @) e depois `previa <caso>`.
3. **Olhe a prévia** e corrija textos em cima de olhos, nariz, boca, queixo ou das faixas vermelhas, que marcam os botões do Instagram.

A prévia é só para você: não mostre nem peça "ok". Ficou certa, siga direto para o vídeo.

## 5. Vídeo

1. Avise que leva uns minutos e rode `video <caso>`.
2. Olhe a folha de quadros que o comando indica: rosto cortado, texto fora do lugar, antes e depois trocados.
3. Entregue o arquivo do caminho impresso em `vídeo:`, com uma linha só. No celular, lembre de baixar e salvar na galeria.
4. **Logo depois do vídeo, pergunte (seleção): "O vídeo está pronto. Quer mudar alguma coisa?"** Opções: *Ficou ótimo*, *Trocar as frases*, *Mudar as áreas* e *Outro estilo*. Mostre só o que existe no estilo: Rápido e Doses não têm frases, Cortina não tem áreas, e em Doses e Mapa a opção é *Mudar áreas ou doses*.

## 6. Ajustes

- **Trocar as frases:** sugira 3 frases para ela escolher (seleção) ou digitar outra.
- **Mudar as áreas** ou **Outro estilo:** repita a pergunta da etapa 1 e aproveite o resto.
- **Pediu outra coisa:** faça, sem perguntar de novo o que já foi dito.

Quase tudo se resolve rodando `plano` com outra opção e repetindo `previa` e `video`. Para mexer em posição, tempo ou letra, veja `references/ajustes.md`. Cada vídeo sai com um número novo, sem apagar os anteriores. Entregue e repita a pergunta do fim da etapa 5.

## Textos na tela

Sem promessa de resultado e sem marca de produto (só o nome genérico do procedimento): publicidade de saúde tem regras, e quem responde é a clínica. Não troque as letras nem invente efeitos; o visual de cada estilo já foi medido e aprovado.
