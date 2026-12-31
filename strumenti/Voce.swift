// La dettatura: il microfono diventa testo. Riconosce tutto macOS, su questo computer: la voce non esce mai da qui.
import AVFoundation
import Speech

/// Chi trasforma l'audio in testo. Ne servono due: quello di macOS 26 capisce piu' lingue e meglio, sui Mac piu' vecchi c'e' quello di prima.
protocol Orecchio: AnyObject {
  var ascolta: @Sendable (AVAudioPCMBuffer) -> Void { get }  // la chiama il filo dell'audio
  func finisci() async  // aspetta anche le ultime parole
}

struct Guasto: Error { let testo: String }

final class Voce {
  private let motore = AVAudioEngine()
  private var orecchio: (any Orecchio)?
  private var giro = 0  // chi preme due volte in fretta annulla l'accensione in corso

  /// Comincia ad ascoltare. `testo` riceve ogni volta tutto quello che ha capito, `finita` il motivo se smette da sola. Torna il problema, se non puo' partire.
  func inizia(_ lingua: String, testo: @escaping @MainActor (String) -> Void, finita: @escaping @MainActor (String) -> Void) async -> String? {
    await basta()
    giro += 1
    let mio = giro
    guard await AVCaptureDevice.requestAccess(for: .audio) else {
      return "OverRam non può usare il microfono. Si attiva in Impostazioni di Sistema, Privacy e sicurezza, Microfono."
    }
    do {
      let nuovo = try await Self.orecchio(lingua, testo: testo) { [weak self] motivo in
        guard let self, mio == giro else { return }
        Task { await self.basta() }
        finita(motivo)
      }
      guard mio == giro else { return await scarta(nuovo) }
      let ingresso = motore.inputNode, formato = ingresso.outputFormat(forBus: 0)
      guard formato.sampleRate > 0, formato.channelCount > 0 else {
        await nuovo.finisci()
        return "Non trovo un microfono. Collegane uno e riprova."
      }
      let ascolta = nuovo.ascolta
      ingresso.installTap(onBus: 0, bufferSize: 4096, format: formato) { @Sendable pezzo, _ in ascolta(pezzo) }
      orecchio = nuovo
      motore.prepare()
      try motore.start()
      return nil
    } catch let guasto as Guasto {
      return guasto.testo
    } catch {
      await basta()
      return "La dettatura non è partita. \(error.localizedDescription)"
    }
  }

  func basta() async {
    giro += 1
    motore.stop()
    motore.inputNode.removeTap(onBus: 0)
    guard let vecchio = orecchio else { return }
    orecchio = nil
    await vecchio.finisci()
  }

  private func scarta(_ nuovo: any Orecchio) async -> String? {
    await nuovo.finisci()
    return nil
  }

  static func orecchio(_ lingua: String, testo: @escaping @MainActor (String) -> Void, guasto: @escaping @MainActor (String) -> Void) async throws -> any Orecchio {
    let codici = ["it": "it-IT", "en": "en-US", "fr": "fr-FR", "es": "es-ES"]
    let locale = Locale(identifier: Locale.preferredLanguages.first { $0.hasPrefix(lingua + "-") } ?? codici[lingua] ?? "en-US")
    if #available(macOS 26, *), SpeechTranscriber.isAvailable, let sua = await SpeechTranscriber.supportedLocale(equivalentTo: locale) {
      return try await OrecchioNuovo(sua, testo: testo, guasto: guasto)
    }
    return try await OrecchioVecchio(locale, testo: testo, guasto: guasto)
  }
}

@available(macOS 26, *)
final class OrecchioNuovo: Orecchio {
  let ascolta: @Sendable (AVAudioPCMBuffer) -> Void
  private let analisi: SpeechAnalyzer
  private let chiudi: () -> Void
  private var lettura: Task<Void, Never>?

  init(_ locale: Locale, testo: @escaping @MainActor (String) -> Void, guasto: @escaping @MainActor (String) -> Void) async throws {
    let modulo = SpeechTranscriber(locale: locale, transcriptionOptions: [], reportingOptions: [.volatileResults], attributeOptions: [])
    do {
      try await AssetInventory.assetInstallationRequest(supporting: [modulo])?.downloadAndInstall()
    } catch {
      throw Guasto(testo: "La dettatura in questa lingua va scaricata da macOS la prima volta. Collegati a internet e riprova.")
    }
    guard let formato = await SpeechAnalyzer.bestAvailableAudioFormat(compatibleWith: [modulo]) else {
      throw Guasto(testo: "Questo Mac non può usare la dettatura in questa lingua.")
    }
    let (flusso, entrata) = AsyncStream.makeStream(of: AnalyzerInput.self), converti = Convertitore(formato)
    ascolta = { if let pezzo = converti($0) { entrata.yield(AnalyzerInput(buffer: pezzo)) } }
    chiudi = { entrata.finish() }
    analisi = SpeechAnalyzer(modules: [modulo])
    lettura = Task {
      var sicuro = ""
      do {
        for try await r in modulo.results {
          let pezzo = String(r.text.characters)
          testo((sicuro + pezzo).trimmingCharacters(in: .whitespacesAndNewlines))
          if r.isFinal { sicuro += pezzo }
        }
      } catch {
        guasto("La dettatura si è interrotta. \(error.localizedDescription)")
      }
    }
    try await analisi.start(inputSequence: flusso)
  }

  func finisci() async {
    chiudi()
    try? await analisi.finalizeAndFinishThroughEndOfInput()
    await lettura?.value
  }
}

/// Porta l'audio del microfono al formato che vuole il riconoscimento. Lo usa solo il filo dell'audio, un pezzo alla volta.
private nonisolated final class Convertitore: @unchecked Sendable {
  private let formato: AVAudioFormat
  private var motore: AVAudioConverter?

  init(_ formato: AVAudioFormat) { self.formato = formato }

  func callAsFunction(_ pezzo: AVAudioPCMBuffer) -> AVAudioPCMBuffer? {
    if motore?.inputFormat != pezzo.format {
      motore = AVAudioConverter(from: pezzo.format, to: formato)
      motore?.primeMethod = .none
    }
    let posto = AVAudioFrameCount((Double(pezzo.frameLength) * formato.sampleRate / pezzo.format.sampleRate).rounded(.up)) + 16
    guard let motore, let fuori = AVAudioPCMBuffer(pcmFormat: formato, frameCapacity: posto) else { return nil }
    nonisolated(unsafe) var dato: AVAudioPCMBuffer? = pezzo  // convert lo chiede subito, qui dentro
    var errore: NSError?
    motore.convert(to: fuori, error: &errore) { _, stato in
      stato.pointee = dato == nil ? .noDataNow : .haveData
      defer { dato = nil }
      return dato
    }
    return errore == nil && fuori.frameLength > 0 ? fuori : nil
  }
}

/// Prima di macOS 26. Solo se la lingua si riconosce sul computer: altrimenti la voce andrebbe ai server di Apple.
final class OrecchioVecchio: Orecchio {
  let ascolta: @Sendable (AVAudioPCMBuffer) -> Void
  private let richiesta = SFSpeechAudioBufferRecognitionRequest()
  private var lavoro: SFSpeechRecognitionTask?
  private var finito = false

  init(_ locale: Locale, testo: @escaping @MainActor (String) -> Void, guasto: @escaping @MainActor (String) -> Void) async throws {
    guard let chi = SFSpeechRecognizer(locale: locale), chi.supportsOnDeviceRecognition else {
      throw Guasto(testo: "Per dettare in questa lingua scaricala prima in Impostazioni di Sistema, Tastiera, Dettatura.")
    }
    let permesso = await withCheckedContinuation { fatto in SFSpeechRecognizer.requestAuthorization { @Sendable in fatto.resume(returning: $0) } }
    guard permesso == .authorized else {
      throw Guasto(testo: "OverRam non può riconoscere la voce. Si attiva in Impostazioni di Sistema, Privacy e sicurezza, Riconoscimento vocale.")
    }
    richiesta.requiresOnDeviceRecognition = true
    richiesta.addsPunctuation = true
    nonisolated(unsafe) let coda = richiesta  // append si puo' chiamare da ogni filo
    ascolta = { coda.append($0) }
    lavoro = chi.recognitionTask(with: richiesta) { @Sendable [weak self] esito, errore in
      let detto = esito?.bestTranscription.formattedString, ultimo = esito?.isFinal ?? false, motivo = errore?.localizedDescription
      Task { @MainActor in
        guard let self, !self.finito else { return }
        if let detto { testo(detto) }
        if ultimo || motivo != nil {
          self.finito = true
          if let motivo { guasto("La dettatura si è interrotta. \(motivo)") }
        }
      }
    }
  }

  func finisci() async {
    richiesta.endAudio()
    for _ in 0..<20 where !finito { try? await Task.sleep(for: .milliseconds(100)) }
    finito = true
    lavoro?.cancel()
  }
}
