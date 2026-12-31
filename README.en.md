# OverRam

**A free AI on your own Mac, without the headache.** ([Italiano](README.md))

It usually takes long guides and commands, and then you download a model that is too dumb or too heavy. OverRam looks at your Mac, suggests a suitable team of models and downloads it.

**Advisor, the team.** A light model reads the question and decides who works. It answers simple things itself. Calculations, code and reasoning go to the heavy one. Long texts are shared: the heavy model gives the instructions, the light one writes, the heavy one points out what to check.

**Models bigger than memory.** OverRam keeps in RAM only the parts in use and reads the rest from disk. Measured example: a 23 GB model on a computer with 16 GB of RAM.

![The OverRam page: choose how much RAM the PC has and see which model it can use](immagini/overram.png)

- **It tells you what your PC can run.** It reads RAM, disk and graphics card, suggests models and downloads them with one button.
- **It reads your documents and photos.** In a thirty-page contract it looks for the relevant passages, answers, and shows the page the answer comes from.
- **The computer does the maths, not the model.** AI models get calculations wrong with great confidence. Here the model decides which calculation is needed, OverRam runs it exactly and shows the steps.
- **It remembers.** In a long chat it keeps your first messages in mind and finds the others when a question is about them. You can also search all your old chats.
- **It builds programs.** OverRam Code reads the files of a project, changes them and tests the result. It always asks first.
- **Everything stays with you.** Questions, answers, files and photos do not leave the computer. The internet is needed to download models. If you turn on Wikipedia search, only the search words are sent there.

It is free and open source. **For now it is ready for Macs with an Apple chip** (M1 or later). The real app needs macOS 14 or later; Windows will come later. The interface is in English, Italian, French and Spanish: it follows your system, and you can change it in Settings. File names, code comments and some messages in the log files are in Italian.

## Installation

1. **Python 3.9 or later.** Get it from [python.org](https://www.python.org/downloads/).
2. **OverRam.** At the top of this page press **Code**, then **Download ZIP**. Extract the folder somewhere of your own. If you use iCloud avoid Documents and Desktop: it would try to upload the models, which are many GB.
3. **Open it.** Open Terminal, type `sh` and a space, drag the file `Avvia.command` into it and press Enter. macOS blocks a double click on files downloaded from the internet.
4. **In the page that opens** press **Settings** at the top, go to **My PC** and press **Run analysis**. OverRam offers to install the engine (about 30 MB) and to download suitable models.

### On a Mac, as a real app

This command, typed in Terminal inside the OverRam folder, puts it in Applications, with its own icon and window: no browser and no Terminal. It needs Apple's compiler; if that is missing, macOS offers to install it.

```bash
sh strumenti/app_mac.sh
```

## What you can do

- **Choose who answers.** **Heavy** reasons better, **Light** is faster, and with **Advisor** they work together: the light model reads the question and answers simple ones, the heavy one handles calculations, code and reasoning. Long texts are shared: the heavy model plans, the light one writes, the heavy one points out what to check.
- **Turn the model on in advance.** It starts as soon as you choose it. The indicator shows whether it is off, starting or on, and one click turns it off and frees the memory.
- **Attach** text, code, PDF, Word documents and photos with **+** or by dragging them. Long documents stay on disk and the model only receives the passages about your question. Summaries can miss details: for a deadline or a clause ask a direct question.
- **Check the figures.** Under the answer OverRam says whether the numbers really appear in the cited passage. It checks numbers only, not whether the sentence is right.
- **Dictate.** On a Mac speech is recognised on the computer.
- **Search** your chats and documents, or Wikipedia if you turn it on for that chat.
- **Projects** collect instructions and files that apply to all their chats.
- **Use the models from other apps** through an address compatible with OpenAI, with a key. It is off by default.

In the app window chats are saved in the `conversazioni` folder, in files that only your user can read but that are not encrypted. In a browser chats disappear when you close the page. To remove OverRam delete its folder, and the app if you made it. OverRam Code projects are separate, in the `OverRam` folder inside your user folder.

## Which models

The catalogue has 30 models in 52 versions, downloaded from Hugging Face only when you ask. As the main model OverRam suggests:

| RAM | Mac with Apple chip | PC without graphics card | PC with an 8 GB card |
|---|---|---|---|
| 8 GB | Qwen3.5 4B | Qwen3.5 4B | Qwen4 35B, very compressed |
| 12 and 16 GB | Qwen4 35B, very compressed | Qwen4 35B, very compressed | Qwen4 35B, very compressed |
| 24 GB | Qwen4 35B, high quality | Qwen4 35B, high quality | Qwen4 35B, high quality |
| 32 GB | Qwen4 35B, high quality | Qwen4 35B, high quality | Qwen3.8-Flash-Next, very compressed |
| 48 GB | Qwen3.8-Flash-Next, compressed | Qwen4 35B, full quality | Qwen3.8-Flash-Next, high quality |
| 64 and 96 GB | Qwen3.8-Flash-Next, high quality | Qwen4 35B, full quality | Qwen3.8-Flash-Next, high quality |
| 128 GB | DeepSeek V4.1 Flash, very compressed | Qwen4 35B, full quality | Qwen3.8-Flash-Next, high quality |

With a card of 16 GB or more the suggestion is Muse Glimmer 1.5 30B. These suggestions are calculated from memory, disk and card, not measured on every PC. The [Italian page](README.md#quali-modelli) has the table up to 512 GB.

## OverRam Code

![An OverRam Code session in the app window](immagini/code.png)

Describe what you want to build or fix and the heavy model does it, one file at a time.

- **You decide.** It shows the lines before changing a file and the command before running it, and waits for your yes.
- **You can go back.** `/annulla` restores the files as they were before your last request. It does not undo what commands did.
- **It stays in the project.** It reads and writes only files in the open folder. Commands are freer: they can read outside the project, but write only there and in a few service folders. Read them before saying yes.

## What to expect

A local model is less capable and slower than paid ones on the internet. Single measurements on a Mac with an Apple chip and 16 GB of RAM, with Qwen4 35B very compressed: a 400-word article took 59 seconds, a 1000-word guide 2 minutes, finding and fixing three errors in two files 68 seconds. With 8 GB of RAM the models are small: fine for chatting, summarising and translating, but they often get programs wrong.

[InferSSD](https://github.com/wici-ai/inferssd) also runs models bigger than memory, and in our test on 30 December 2026 it was faster: 5 to 16% when writing, more when reading and starting. OverRam focuses on something else: it picks models for your PC, makes them work as a team, cites document pages and builds programs asking for permission. The numbers are on the [Italian page](README.md#rispetto-agli-altri-programmi).

## What has really been tested

- **A real Mac with an Apple chip and 16 GB:** chat, documents, photos, calculations, search and OverRam Code, in single tests with material we prepared. Dictation with recorded voices only. Translations have not been reviewed by native speakers yet.
- **Linux in virtual machines with 4 to 12 GB, no graphics card:** installation, downloads, chat and OverRam Code with small models. Not the newer features: calculations, chat search, long documents, photos, PDF, Wikipedia, dictation, languages.
- **Windows programs under CrossOver:** installation, chat and OverRam Code with small models. Nobody has tried it on a real Windows PC yet, nor the app window there.
- **Never tried:** real NVIDIA, AMD and Intel cards, and models heavier than Qwen4 35B very compressed.

If you use it on one of these PCs, please tell us in an issue.

## Frequently asked questions

- **Is it as good as ChatGPT?** No. It is slower and less capable than paid services. It is fine for writing, summarising, translating, asking about a document and small programs. For hard work an online service does better.
- **What does it cost?** Nothing: no subscription and no account. You need disk space (about 26 GB for the team on a 16 GB Mac), time to download it and a little electricity.
- **Does it work offline?** Yes, once the engine and models are downloaded. Only Wikipedia search needs the internet, and it is off until you turn it on.
- **Is 8 GB of RAM enough?** Yes, with small models: fine for texts and summaries, often wrong with programs.
- **When is Windows coming?** Later. The code already has parts for Windows and Linux, but nobody has tried it on a real Windows PC yet, so for now we do not offer it.

## If something goes wrong

- **The page does not open:** copy the address written in the terminal window into your browser.
- **It is very slow:** close heavy apps or choose a smaller model.
- **A download stops:** press the button again, it continues from where it was.
- **Anything else:** details are in `motore.log`, `codice.log` and `errori.log`. If you attach them to an issue, first check that they contain nothing private.

## Contributing, licence and thanks

See [CONTRIBUTING.md](CONTRIBUTING.md). OverRam only uses Python's standard library; the engine is [llama.cpp](https://github.com/ggml-org/llama.cpp).

OverRam is released under the [MIT licence](LICENSE). Each model has its own licence, shown next to its name: read it if you use the model for work. PDFs are read by Mozilla's [pdf.js](https://github.com/mozilla/pdf.js) (Apache 2.0). The look of OverRam Code is inspired by Claude Code. OverRam is an independent project, not affiliated with Anthropic or the other companies mentioned. Trademarks belong to their owners; Tux is by Larry Ewing.
