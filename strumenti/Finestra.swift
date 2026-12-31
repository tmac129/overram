// L'app per Mac: una finestra con dentro la pagina di OverRam. Accende app.py all'apertura e lo spegne alla chiusura.
// La costruisce strumenti/app_mac.sh, che scrive in Info.plist la cartella di OverRam.
import AppKit
import PDFKit
import Vision
import WebKit

@main
final class OverRam: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler, WKScriptMessageHandlerWithReply {
  private let programma = Process()
  private let ingresso = Pipe()  // finche' resta aperto app.py sa che ci siamo, anche se veniamo chiusi di colpo
  private let chiave = UUID().uuidString + UUID().uuidString
  private var finestra: NSWindow!
  private var pagina: WKWebView!
  private var indirizzo: URL?
  private var inChiusura = false
  private nonisolated static let cartella = URL(filePath: Bundle.main.object(forInfoDictionaryKey: "OverRamCartella") as? String ?? "/")
  private let voce = Voce()

  static func main() {
    let app = NSApplication.shared, delegato = OverRam()
    app.delegate = delegato
    withExtendedLifetime(delegato) { app.run() }
  }

  func applicationDidFinishLaunching(_: Notification) {
    NSApp.mainMenu = menu()
    apriFinestra()
    Task { await accendi() }
  }

  // MARK: la lingua

  /// Scelta nelle impostazioni (lingua.txt), altrimenti quella del Mac. Le parole sono le stesse della pagina: lingue.json, con l'italiano come chiave.
  private nonisolated static func lingua() -> String {
    let lingue = ["it", "en", "fr", "es"], scritta = (try? String(contentsOf: cartella.appending(path: "lingua.txt"), encoding: .utf8))?.trimmingCharacters(in: .whitespacesAndNewlines)
    return [scritta ?? ""].first(where: lingue.contains) ?? Locale.preferredLanguages.map { String($0.prefix(2)) }.first(where: lingue.contains) ?? "en"
  }

  private var parole = OverRam.leggiParole()

  private static func leggiParole() -> [String: String] {
    guard let n = ["en", "fr", "es"].firstIndex(of: lingua()), let dati = try? Data(contentsOf: cartella.appending(path: "lingue.json")),
      let tutte = try? JSONDecoder().decode([String: [String]].self, from: dati)
    else { return [:] }
    return tutte.compactMapValues { $0.indices.contains(n) ? $0[n] : nil }
  }

  private func t(_ testo: String, _ valore: String = "") -> String { (parole[testo] ?? testo).replacing("{1}", with: valore) }

  // MARK: il programma

  private func accendi() async {
    let cartella = Self.cartella
    let avvio = cartella.appending(path: "Avvia.command"), registro = cartella.appending(path: "app.log")
    guard FileManager.default.fileExists(atPath: avvio.path) else {
      return rinuncia(t("Non trovo la cartella di OverRam"), t("Era in {1}. Rimettila lì, oppure apri il Terminale e lancia strumenti/app_mac.sh dalla posizione nuova.", cartella.path))
    }
    let uscita = Pipe()
    programma.executableURL = URL(filePath: "/bin/sh")
    programma.arguments = [avvio.path, "--app"]
    let paese = ["it": "it_IT", "fr": "fr_FR", "es": "es_ES"][Self.lingua()] ?? "en_US"
    programma.environment = ProcessInfo.processInfo.environment.merging(["LANG": paese + ".UTF-8"]) { $1 }  // dal Finder LANG manca, e app.py risponderebbe in inglese
    programma.standardInput = ingresso
    programma.standardOutput = uscita
    FileManager.default.createFile(atPath: registro.path, contents: nil)
    programma.standardError = try? FileHandle(forWritingTo: registro)
    programma.terminationHandler = { _ in Task { @MainActor in self.spento() } }
    do {
      try programma.run()
      try ingresso.fileHandleForWriting.write(contentsOf: Data("\(chiave)\n".utf8))
      var prima: String?
      for try await riga in uscita.fileHandleForReading.bytes.lines {
        prima = riga
        break
      }
      guard let porta = prima.flatMap({ Int($0) }), let url = URL(string: "http://127.0.0.1:\(porta)/") else {
        let errori = (try? String(contentsOf: registro, encoding: .utf8)) ?? ""
        return rinuncia(t("OverRam non è partita"), prima ?? String(errori.suffix(600)))
      }
      indirizzo = url
      pagina.load(URLRequest(url: url))
    } catch {
      rinuncia(t("OverRam non è partita"), error.localizedDescription)
    }
  }

  private func spento() {
    if inChiusura {
      NSApp.reply(toApplicationShouldTerminate: true)
    } else if indirizzo != nil {  // se non era ancora partita, il motivo lo dice accendi()
      rinuncia(t("OverRam si è chiusa all'improvviso"), t("Riaprila. Se succede ancora, i dettagli sono nel file app.log nella cartella di OverRam."))
    }
  }

  private func rinuncia(_ titolo: String, _ testo: String) {
    guard !inChiusura else { return }
    let avviso = NSAlert()
    avviso.messageText = titolo
    avviso.informativeText = testo
    avviso.runModal()
    NSApp.terminate(nil)
  }

  func applicationShouldTerminateAfterLastWindowClosed(_: NSApplication) -> Bool { true }

  func applicationShouldTerminate(_: NSApplication) -> NSApplication.TerminateReply {
    guard programma.isRunning else { return .terminateNow }
    guard !inChiusura else { return .terminateLater }
    inChiusura = true
    finestra.orderOut(nil)
    programma.terminate()  // mai di forza: deve prima spegnere i modelli, che altrimenti resterebbero nella RAM
    return .terminateLater
  }

  // MARK: la finestra

  private func apriFinestra() {
    let regole = WKWebViewConfiguration(), dalla = regole.userContentController
    dalla.addUserScript(WKUserScript(source: "window.overram = '\(chiave)'; document.documentElement.classList.add('app');", injectionTime: .atDocumentStart, forMainFrameOnly: true))
    dalla.add(self, name: "finestra")
    dalla.addScriptMessageHandler(self, contentWorld: .page, name: "cartella")
    dalla.addScriptMessageHandler(self, contentWorld: .page, name: "file")
    dalla.addScriptMessageHandler(self, contentWorld: .page, name: "voce")
    pagina = WKWebView(frame: .zero, configuration: regole)
    pagina.navigationDelegate = self
    pagina.uiDelegate = self
    if let salvato = UserDefaults.standard.object(forKey: "grandezza") as? Double { pagina.pageZoom = salvato }
    let fondo = NSColor(name: nil) { $0.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua ? NSColor(srgbRed: 19 / 255, green: 25 / 255, blue: 24 / 255, alpha: 1) : NSColor(srgbRed: 244 / 255, green: 247 / 255, blue: 245 / 255, alpha: 1) }
    pagina.underPageBackgroundColor = fondo

    finestra = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1100, height: 780), styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView], backing: .buffered, defer: false)
    finestra.title = "OverRam"
    finestra.titleVisibility = .hidden
    finestra.titlebarAppearsTransparent = true
    finestra.toolbar = NSToolbar()  // vuota: serve solo a dare alla barra l'altezza di quella della pagina
    finestra.toolbarStyle = .unifiedCompact
    finestra.titlebarSeparatorStyle = .none
    finestra.backgroundColor = fondo
    finestra.contentMinSize = NSSize(width: 760, height: 520)
    finestra.contentView = pagina
    finestra.isReleasedWhenClosed = false
    finestra.delegate = self
    finestra.center()
    finestra.setFrameAutosaveName("OverRam")
    finestra.makeKeyAndOrderFront(nil)
    NSApp.activate()
  }

  func windowDidEnterFullScreen(_: Notification) { schermoIntero(true) }
  func windowDidExitFullScreen(_: Notification) { schermoIntero(false) }
  private func schermoIntero(_ si: Bool) {
    finestra.toolbar?.isVisible = !si
    pagina.evaluateJavaScript("document.documentElement.classList.toggle('schermo-intero', \(si))")
  }

  // MARK: quello che chiede la pagina

  func userContentController(_: WKUserContentController, didReceive messaggio: WKScriptMessage) {
    if messaggio.body as? String == "esci" {
      NSApp.terminate(nil)
    } else if messaggio.body as? String == "finito" {
      if !NSApp.isActive { NSApp.requestUserAttention(.informationalRequest) }  // un salto nel Dock: una risposta puo' richiedere minuti
    } else if messaggio.body as? String == "lingua" {
      parole = Self.leggiParole()
      NSApp.mainMenu = menu()
    } else if let tema = messaggio.body as? String {
      NSApp.appearance = tema.isEmpty ? nil : NSAppearance(named: tema == "dark" ? .darkAqua : .aqua)
    } else if messaggio.body as? Int == 2 {
      finestra.performZoom(nil)
    } else if let evento = NSApp.currentEvent, NSEvent.pressedMouseButtons & 1 == 1 {
      finestra.performDrag(with: evento)
    }
  }

  func userContentController(_: WKUserContentController, didReceive messaggio: WKScriptMessage) async -> (Any?, String?) {
    if messaggio.name == "file" { return (await file(messaggio.body as? [String: String]), nil) }
    if messaggio.name == "voce" { return (await detta(messaggio.body as? [String: String] ?? [:]), nil) }
    let scelta = NSOpenPanel()
    scelta.canChooseFiles = false
    scelta.canChooseDirectories = true
    scelta.canCreateDirectories = true
    scelta.prompt = t("Apri")
    scelta.message = t("Scegli la cartella del progetto su cui lavorare")
    return (await scelta.beginSheetModal(for: finestra) == .OK ? scelta.url?.path : nil, nil)
  }

  /// La pagina riceve ogni volta tutto quello che la voce ha detto finora, e sa se si e' smesso di ascoltare.
  private func detta(_ d: [String: String]) async -> String? {
    guard d["fai"] == "inizia" else {
      await voce.basta()
      return nil
    }
    return await voce.inizia(d["lingua"] ?? "it") { [weak self] in self?.dilla("dettato", $0) } finita: { [weak self] in self?.dilla("zitto", $0) }
  }

  private func dilla(_ funzione: String, _ testo: String) {
    pagina.callAsyncJavaScript("\(funzione)(testo)", arguments: ["testo": testo], in: nil, in: .page)
  }

  /// I file da allegare: quello trascinato nella pagina, oppure quelli scelti dal pannello. Le scansioni richiedono tempo, quindi si leggono fuori dal filo della finestra.
  private func file(_ arrivato: [String: String]?) async -> [[String: String]] {
    if let nome = arrivato?["nome"] {
      let dati = Data(base64Encoded: arrivato?["dati"] ?? "")
      return [await Task.detached { Self.leggi(nome, dati) }.value]
    }
    let scelta = NSOpenPanel()
    scelta.allowsMultipleSelection = true
    scelta.prompt = t("Aggiungi")
    scelta.message = t("Scegli testi, codice, PDF, documenti Word o foto")
    guard await scelta.beginSheetModal(for: finestra) == .OK else { return [] }
    let scelti = scelta.urls
    return await Task.detached {
      scelti.map { url in
        let nome = url.lastPathComponent, peso = (try? url.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? 0
        return peso > 40_000_000 ? ["nome": nome, "errore": "\(nome) è troppo grande: il limite è 40 MB."] : Self.leggi(nome, try? Data(contentsOf: url))
      }
    }.value
  }

  private nonisolated static func leggi(_ nome: String, _ dati: Data?) -> [String: String] {
    guard let dati else { return ["nome": nome, "errore": "Non riesco ad aprire \(nome)."] }
    let formati: [String: NSAttributedString.DocumentType] = ["docx": .officeOpenXML, "doc": .docFormat, "rtf": .rtf, "odt": .openDocument]
    let tipo = (nome as NSString).pathExtension.lowercased(), testo: String?
    switch tipo {
    case "png", "jpg", "jpeg", "heic", "heif", "webp", "tif", "tiff", "gif", "bmp":
      guard let foto = foto(dati) else { return ["nome": nome, "errore": "Non riesco ad aprire la foto \(nome)."] }
      return ["nome": nome, "foto": foto]
    case "pdf":
      guard let pdf = PDFDocument(data: dati) else { return ["nome": nome, "errore": "Non riesco a leggere \(nome): il PDF sembra rovinato."] }
      guard !pdf.isLocked else { return ["nome": nome, "errore": "\(nome) è protetto da una password: salvane una copia senza."] }
      testo = pagine(pdf)
    case _ where formati[tipo] != nil:
      testo = try? NSAttributedString(data: dati, options: [.documentType: formati[tipo]!], documentAttributes: nil).string
    default:
      testo = dati.contains(0) ? nil : String(data: dati, encoding: .utf8) ?? String(data: dati, encoding: .windowsCP1252)
    }
    guard let testo else { return ["nome": nome, "errore": "Non riesco a leggere \(nome): vanno bene testi, codice, PDF, Word e foto."] }
    guard testo.contains(where: { !$0.isWhitespace }) else { return ["nome": nome, "errore": "In \(nome) non ho trovato testo."] }
    return ["nome": nome, "testo": testo]
  }

  /// Una foto rimpicciolita e in JPEG: al modello bastano 1280 punti di lato, e cosi' la chat resta leggera.
  private nonisolated static func foto(_ dati: Data) -> String? {
    let opzioni: [CFString: Any] = [kCGImageSourceCreateThumbnailFromImageAlways: true, kCGImageSourceCreateThumbnailWithTransform: true, kCGImageSourceThumbnailMaxPixelSize: 1280]
    guard let fonte = CGImageSourceCreateWithData(dati as CFData, nil), let immagine = CGImageSourceCreateThumbnailAtIndex(fonte, 0, opzioni as CFDictionary),
      let tela = CGContext(data: nil, width: immagine.width, height: immagine.height, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)
    else { return nil }
    let area = CGRect(x: 0, y: 0, width: immagine.width, height: immagine.height)
    tela.setFillColor(.white)  // in JPEG il trasparente diventa nero, e una scritta nera sparirebbe
    tela.fill(area)
    tela.draw(immagine, in: area)
    guard let piena = tela.makeImage(), let jpeg = NSBitmapImageRep(cgImage: piena).representation(using: .jpeg, properties: [.compressionFactor: 0.85]) else { return nil }
    return "data:image/jpeg;base64," + jpeg.base64EncodedString()
  }

  /// Il testo di ogni pagina, separate da «\f». Le pagine senza testo sono scansioni: le legge il riconoscimento di macOS, sul computer.
  private nonisolated static func pagine(_ pdf: PDFDocument) -> String {
    var scansioni = 0
    let prima = lingua()
    return (0..<pdf.pageCount).map { n in
      autoreleasepool {
        guard let pagina = pdf.page(at: n) else { return "" }
        let testo = pagina.string ?? ""
        guard !testo.contains(where: { !$0.isWhitespace }), scansioni < 100 else { return testo }  // shortcut: 100 pagine di scansione, circa un minuto; se serve di piu', mostrare l'avanzamento
        scansioni += 1
        let lati = pagina.bounds(for: .mediaBox).size, scala = 2000 / max(lati.width, lati.height, 1)
        var spazio = CGRect.zero
        guard let immagine = pagina.thumbnail(of: CGSize(width: lati.width * scala, height: lati.height * scala), for: .mediaBox).cgImage(forProposedRect: &spazio, context: nil, hints: nil) else { return "" }
        let richiesta = VNRecognizeTextRequest()
        let tutte = ["it-IT", "en-US", "fr-FR", "es-ES"]
        richiesta.recognitionLanguages = tutte.filter { $0.hasPrefix(prima) } + tutte.filter { !$0.hasPrefix(prima) }
        try? VNImageRequestHandler(cgImage: immagine).perform([richiesta])
        // in una bolletta la voce e il suo importo sono due pezzi lontani: se stanno alla stessa altezza e il secondo e' corto, vanno sulla stessa riga
        let pezzi = richiesta.results ?? [], importo = { (p: VNRecognizedTextObservation) in p.boundingBox.width < 0.3 && p.boundingBox.minX > 0.3 }
        var righe: [(y: CGFloat, testo: String)] = []
        for pezzo in pezzi.filter({ !importo($0) }) + pezzi.filter(importo) {
          guard let testo = pezzo.topCandidates(1).first?.string else { continue }
          let r = pezzo.boundingBox
          if importo(pezzo), let i = righe.firstIndex(where: { abs($0.y - r.midY) < r.height / 2 }) { righe[i].testo += "  " + testo } else { righe.append((r.midY, testo)) }
        }
        return righe.map(\.testo).joined(separator: "\n")
      }
    }.joined(separator: "\u{0C}")
  }

  /// Nella finestra sta solo la pagina di OverRam: i collegamenti si aprono nel browser.
  func webView(_: WKWebView, decidePolicyFor azione: WKNavigationAction) async -> WKNavigationActionPolicy {
    guard let url = azione.request.url else { return .cancel }
    if let indirizzo, url.host() == indirizzo.host(), url.port == indirizzo.port { return .allow }
    if azione.navigationType == .linkActivated, ["http", "https"].contains(url.scheme) { NSWorkspace.shared.open(url) }
    return .cancel
  }

  func webView(_: WKWebView, createWebViewWith _: WKWebViewConfiguration, for azione: WKNavigationAction, windowFeatures _: WKWindowFeatures) -> WKWebView? {
    if let url = azione.request.url, ["http", "https"].contains(url.scheme) { NSWorkspace.shared.open(url) }
    return nil
  }

  func webView(_: WKWebView, didStartProvisionalNavigation _: WKNavigation!) { Task { await voce.basta() } }  // ricaricata la pagina, nessuno potrebbe piu' spegnere il microfono

  func webViewWebContentProcessDidTerminate(_ pagina: WKWebView) { pagina.reload() }  // con poca memoria macOS puo' chiudere la pagina

  // MARK: i menu

  private func menu() -> NSMenu {  // `vista`: il JavaScript da lanciare nella pagina
    func voce(_ titolo: String, _ azione: Selector?, _ tasto: String = "", _ modi: NSEvent.ModifierFlags = .command, vista: String? = nil) -> NSMenuItem {
      let v = NSMenuItem(title: t(titolo), action: azione, keyEquivalent: tasto)
      v.keyEquivalentModifierMask = modi
      v.representedObject = vista
      return v
    }
    func tendina(_ titolo: String, _ voci: [NSMenuItem]) -> NSMenuItem {
      let v = NSMenuItem(), m = NSMenu(title: t(titolo))
      m.items = voci
      v.submenu = m
      return v
    }
    let vai = #selector(vai(_:)), barra = NSMenu()
    let finestre = tendina("Finestra", [voce("Contrai", #selector(NSWindow.performMiniaturize(_:)), "m"), voce("Chiudi", #selector(NSWindow.performClose(_:)), "w")])
    barra.items = [
      tendina("OverRam", [
        voce("Informazioni su OverRam", #selector(NSApplication.orderFrontStandardAboutPanel(_:))), .separator(),
        voce("Impostazioni…", vai, ",", vista: "vista('impostazioni')"), .separator(),
        voce("Nascondi OverRam", #selector(NSApplication.hide(_:)), "h"), voce("Nascondi altre", #selector(NSApplication.hideOtherApplications(_:)), "h", [.command, .option]), .separator(),
        voce("Esci da OverRam", #selector(NSApplication.terminate(_:)), "q"),
      ]),
      tendina("File", [voce("Nuovo", vai, "n", vista: "nuovo_()")]),
      tendina("Modifica", [
        voce("Annulla modifica", Selector(("undo:")), "z"), voce("Ripristina", Selector(("redo:")), "z", [.command, .shift]), .separator(),
        voce("Taglia", #selector(NSText.cut(_:)), "x"), voce("Copia", #selector(NSText.copy(_:)), "c"),
        voce("Incolla", #selector(NSText.paste(_:)), "v"), voce("Seleziona tutto", #selector(NSText.selectAll(_:)), "a"),
      ]),
      tendina("Vista", [
        voce("Chat", vai, "1", vista: "vista('chat')"), voce("Code", vai, "2", vista: "vista('code')"), voce("Modelli", vai, "3", vista: "vista('modelli')"), .separator(),
        voce("Cerca", vai, "k", vista: "cerca()"), voce("Conversazioni", vai, "b", vista: "lato()"), .separator(),
        voce("Ingrandisci il testo", #selector(grandezza(_:)), "+"), voce("Rimpicciolisci il testo", #selector(grandezza(_:)), "-"), voce("Dimensione normale", #selector(grandezza(_:)), "0"), .separator(),
        voce("A tutto schermo", #selector(NSWindow.toggleFullScreen(_:)), "f", [.command, .control]),
      ]),
      finestre,
    ]
    NSApp.windowsMenu = finestre.submenu
    return barra
  }

  @objc private func grandezza(_ voce: NSMenuItem) {
    let passo = ["+": 0.1, "-": -0.1][voce.keyEquivalent]
    pagina.pageZoom = passo.map { min(1.6, max(0.8, pagina.pageZoom + $0)) } ?? 1
    UserDefaults.standard.set(Double(pagina.pageZoom), forKey: "grandezza")
  }

  @objc private func vai(_ voce: NSMenuItem) {
    if let azione = voce.representedObject as? String { pagina.evaluateJavaScript("\(azione); 0") }
  }
}
