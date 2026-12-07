---
name: antes-depois
description: Cria vídeo vertical de antes e depois de harmonização facial (Reels, TikTok) em 8 estilos, com fotos ou vídeos. Use sempre que pedirem antes e depois ou vídeo do resultado de uma paciente.
metadata:
  version: "22"
---

# Antes e depois

Transforme as fotos (ou vídeos) de antes e depois de uma paciente num vídeo vertical pronto para postar. Os scripts calculam e desenham; você conversa, confere e entrega.

Quem usa é gente de clínica, quase sempre pelo celular. Fale em português, curto, sem termos técnicos (nada de comando, script ou nome de pasta na conversa) e junte as perguntas numa mensagem só.

## Como rodar

Um comando faz tudo e instala sozinho o que faltar (até 2 minutos na primeira vez de cada conversa):

```
python3 "<pasta desta skill>/scripts/ad.py" <etapa> <caso> [opções]
```

- **`<caso>`** é a pasta da paciente. No celular ou no site, use `~/antes-depois/<nome-curto>`: ela é criada e as fotos são copiadas para lá. No computador, use a pasta onde as fotos já estão; o que é gerado fica em `_CLAUDE/` dentro dela, e as fotos nunca são movidas nem alteradas.
- **No Windows**, use `python` no lugar de `python3`. Sem Python instalado, avise que falta instalar e, com o "sim", rode `powershell -ExecutionPolicy Bypass -File "<pasta desta skill>/scripts/instalar.ps1"`; daí em diante o Python é `~/.antes-depois/venv/Scripts/python.exe`.
- **Se a saída disser CONTINUA, ou se o comando for cortado por tempo**, rode o mesmo comando de novo até terminar. Servidores limitam o tempo de cada comando, e tanto a instalação quanto o vídeo retomam de onde pararam.
- **Se falhar**, rode a etapa `diagnostico`, que diz o que está faltando.
- **Se você não consegue rodar comandos nesta conversa**, peça para a pessoa ligar "Execução de código e criação de arquivos" nas configurações do Claude (no app: foto de perfil, Recursos) e abrir uma conversa nova.

## 1. Entender o pedido

São quatro informações: as **fotos**, o **estilo**, as **áreas tratadas** e o **@ da clínica** para o fim do vídeo. Veja o que já foi dito ou enviado e pergunte só o que falta. Se faltar tudo, por exemplo:

> Vamos fazer! Me manda:
> 📸 as fotos do **antes** e do **depois** (de frente e meio de lado, se tiver)
> 🎬 o **estilo** (lista abaixo)
> 💉 as **áreas** tratadas
> 📱 o **@** da clínica

| Estilo | Como é | Tempo | Precisa de |
|---|---|---|---|
| **Cortina** | antes e depois lado a lado, deslizando | 12 s | só as fotos |
| **Rápido** | marcações na batida, sem texto | 10 s | áreas |
| **Contorno** | linhas brancas no rosto e uma frase | 15 s | áreas |
| **Foco** | abre desfocado com uma objeção e mostra o que foi feito | 20 s | áreas |
| **Doses** | a dose em cima de cada área | 25 s | áreas e doses |
| **Mapa** | a câmera visita cada área com a dose | 30 s | áreas e doses |
| **Cartão** | cartão de vidro elegante com chamada para agendar | 30 s | áreas |
| **Anotações** | problema e solução escritos no rosto | 35 s | áreas |

Na conversa, mostre os estilos como lista de uma linha cada (tabela não cabe na tela do celular), com o link dos exemplos em vídeo: https://biblioteca-antes-depois.vercel.app

Quem não sabe escolher: **Contorno** se disser as áreas, **Cortina** se só mandar fotos.

No computador, `configurar --mostrar` traz o @, o estilo, a música e o tipo de texto já salvos: não pergunte de novo. No primeiro uso, salve com `configurar --final "@clinica" --estilo contorno` (e `--textos efeito|procedimento`, `--musica <arquivo>|app|nenhuma`, se a pessoa disser). No celular isso se perde entre conversas; se o @ estiver na memória ou no histórico, use.

**Áreas:** olheira, terco_medio (malar, maçã do rosto), mandibula, queixo (mento), labios, bigode_chines, temporas, nariz, marionete (menos em anotacoes). Só no doses: glabela, testa, pes_de_galinha.

Áreas e doses vêm sempre da pessoa. São informação clínica e vão a público com o nome da clínica, então não deduza pela foto nem complete o que faltou. As pacientes já autorizaram o uso da imagem: não pergunte sobre isso.

## 2. Preparar as fotos

```
preparar <caso> --antes A.jpg B.jpg --depois C.jpg D.jpg
```

- Olhe as fotos e separe antes de depois. No celular elas ficam em `/mnt/user-data/uploads`; se a pasta estiver vazia, peça para reenviar pelo botão de anexar. Se não for óbvio quais são quais, pergunte: trocar é o pior erro que este vídeo pode ter.
- O ângulo (frente, ¾, lado) e os pares são descobertos sozinhos. Se os nomes já dizem tudo (`antes-frente.jpg`), basta `preparar <caso>`.
- Também entram aqui, se existirem: `--musica`, `--durante` (foto do dia do procedimento) e `--logo`.
- Veja `_CLAUDE/folha_preparo.png` (antes, depois e os dois sobrepostos). Rosto duplicado na sobreposição quer dizer que as fotos não casam: sugira outra.
- Conte só os avisos que a pessoa pode resolver. Resolução baixa, por exemplo, se resolve mandando o arquivo original.

Se as fotos não servirem ou ainda forem ser feitas, veja `references/como-gravar.md`.

## 3. Música (opcional)

`musica <caso>` acha as batidas e o momento alto da faixa, para o depois aparecer nele. Sem música, pule esta etapa: o vídeo sai num ritmo padrão e a pessoa põe a música no Instagram.

Se ela quiser sincronia com uma faixa do Instagram, peça uma gravação de tela com a música tocando e use `musica <caso> <arquivo> --app`. O vídeo sai sem som, no tempo da faixa, e no fim você diz em que segundo ela deve começar.

## 4. Prévia

1. **Leia `references/estilo-<estilo>.md`** (anotacoes, mapa, rapido, contorno, cartao, doses, foco ou cortina). Ele diz o que o estilo precisa, o comando do `plano` e o que conferir.
2. Rode `plano <caso> --estilo … --areas … --final "@clinica"` (`--final nenhum` se não quiser o @) e depois `previa <caso>`.
3. **Olhe primeiro a prévia de conferência** e corrija textos em cima de olhos, nariz, boca, queixo ou das faixas vermelhas, que marcam os botões do Instagram.
4. Mostre a outra, **a prévia limpa**, e espere o "ok". Desenhar o vídeo demora, e mudar agora é rápido.

## 5. Vídeo

1. Avise que leva uns minutos e rode `video <caso>`.
2. Olhe a folha de quadros que o comando indica: rosto cortado, texto fora do lugar, antes e depois trocados.
3. Entregue o arquivo do caminho impresso em `vídeo:`, com uma linha só. No celular, lembre de baixar e salvar na galeria.

## 6. Ajustes

Quase tudo se resolve rodando `plano` com outra opção e repetindo `previa` e `video`. Para mexer em posição, tempo ou letra, veja `references/ajustes.md`. Cada vídeo sai com um número novo, sem apagar os anteriores.

## Textos na tela

Sem promessa de resultado e sem marca de produto (só o nome genérico do procedimento): publicidade de saúde tem regras, e quem responde é a clínica. Não troque as letras nem invente efeitos; o visual de cada estilo já foi medido e aprovado.
