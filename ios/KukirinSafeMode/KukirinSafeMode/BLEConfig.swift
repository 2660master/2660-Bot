//
//  BLEConfig.swift
//  KukirinSafeMode
//
//  ╔══════════════════════════════════════════════════════════════════════════╗
//  ║                                                                          ║
//  ║   ⚙️   DIT IS HET ENIGE BESTAND DAT JE HOEFT AAN TE PASSEN.               ║
//  ║                                                                          ║
//  ║   Vul hieronder de UUIDs en command-bytes in die je uit nRF Connect of    ║
//  ║   uit de gedecompileerde APK haalt. Zie ios/PROTOCOL-SNIFFING.md voor     ║
//  ║   stap-voor-stap instructies om die waarden te vinden.                    ║
//  ║                                                                          ║
//  ║   Zolang deze velden leeg zijn draait de app gewoon, maar toont hij op    ║
//  ║   het beginscherm precies wat er nog ontbreekt, en kun je via het         ║
//  ║   tandwiel-icoon rechtsboven de "Diagnose"-modus gebruiken om de UUIDs    ║
//  ║   van de scooter uit te lezen zonder externe apps.                        ║
//  ║                                                                          ║
//  ╚══════════════════════════════════════════════════════════════════════════╝
//

import CoreBluetooth
import Foundation

enum BLEConfig {

    // ══════════════════════════════════════════════════════════════════════
    // MARK: - 1. APPARAAT HERKENNEN
    // ══════════════════════════════════════════════════════════════════════

    /// Namen (of stukjes van namen) waaraan de scooter herkend wordt tijdens
    /// het scannen. Hoofdletterongevoelig, "bevat"-match.
    ///
    /// Vul hier de naam in die je in nRF Connect ziet staan bij je scooter.
    /// Meerdere varianten mogen, bijvoorbeeld:
    ///
    ///     static let deviceNameFilters: [String] = ["KUKIRIN", "G2"]
    ///
    /// Laat leeg als je de naam nog niet weet — de app verbindt dan niet
    /// automatisch, maar laat in Diagnose alle gevonden apparaten zien zodat
    /// je er zelf één kunt kiezen.
    static let deviceNameFilters: [String] = [
        // "VUL_HIER_DE_ADVERTISED_NAME_IN",
    ]

    // ══════════════════════════════════════════════════════════════════════
    // MARK: - 2. UUIDs
    // ══════════════════════════════════════════════════════════════════════
    //
    // Formaat: 16-bit ("FFE0") of volledige 128-bit
    // ("0000FFE0-0000-1000-8000-00805F9B34FB"). Beide werken.

    /// De GATT-service waar de write- en notify-characteristic in zitten.
    /// Mag leeg blijven: de app scant dan zonder servicefilter en zoekt de
    /// characteristics in álle services. Invullen is wel sneller en zuiniger.
    static let serviceUUIDString: String = ""

    /// De characteristic waar het safe-mode-commando naartoe geschreven wordt.
    /// Deze heeft in nRF Connect de property WRITE of WRITE NO RESPONSE.
    /// ⚠️ VERPLICHT — zonder deze waarde kan de app niets versturen.
    static let writeCharacteristicUUIDString: String = ""

    /// De characteristic waarop de scooter antwoorden terugstuurt.
    /// Deze heeft in nRF Connect de property NOTIFY of INDICATE.
    /// Optioneel: zonder deze waarde toont de app alleen "verstuurd" in plaats
    /// van een echte bevestiging van de scooter.
    static let notifyCharacteristicUUIDString: String = ""

    // ══════════════════════════════════════════════════════════════════════
    // MARK: - 3. COMMANDO-BYTES
    // ══════════════════════════════════════════════════════════════════════

    /// De bytes die de 25 km/u-begrenzer (safe mode) AANzetten.
    /// ⚠️ VERPLICHT. Voorbeeld van de schrijfwijze (dit zijn GEEN echte waarden):
    ///
    ///     static let safeModeOnBytes: [UInt8] = [0x01, 0x02, 0x03]
    ///
    static let safeModeOnBytes: [UInt8] = []

    /// De bytes die safe mode weer UITzetten. Optioneel.
    /// Laat leeg en de "Safe mode uit"-knop verschijnt niet in de app.
    static let safeModeOffBytes: [UInt8] = []

    /// Commando's die de scooter eerst wil ontvangen voordat hij andere
    /// commando's accepteert (login / handshake / "unlock"). Optioneel.
    /// Worden in volgorde verstuurd, direct na het verbinden.
    ///
    ///     static let handshakeBytes: [[UInt8]] = [[0xAA, 0xBB], [0xCC]]
    ///
    static let handshakeBytes: [[UInt8]] = []

    /// Pauze tussen twee handshake-commando's.
    static let handshakeDelay: TimeInterval = 0.15

    /// Hoe er geschreven wordt. Kijk in nRF Connect naar de property van de
    /// write-characteristic:
    ///   • staat er "WRITE"            → `.withResponse`
    ///   • staat er "WRITE NO RESPONSE" → `.withoutResponse`
    /// Staan ze er allebei, dan is `.withResponse` de veiligste keuze: je
    /// krijgt dan van iOS te horen of de write daadwerkelijk aankwam.
    static let writeType: CBCharacteristicWriteType = .withResponse

    // ══════════════════════════════════════════════════════════════════════
    // MARK: - 4. CHECKSUM / FRAMING (optioneel)
    // ══════════════════════════════════════════════════════════════════════

    /// Laatste bewerking op de bytes vlak vóór het versturen. Veel
    /// scooterprotocollen zetten achter de payload nog een checksum-byte.
    /// Weet je dat nog niet, laat dit dan staan zoals het staat: de bytes
    /// uit hierboven gaan er dan ongewijzigd uit.
    ///
    /// Blijkt uit de APK dat er een checksum bij moet, haal dan één van de
    /// onderstaande regels uit commentaar (of schrijf je eigen variant):
    static func finalize(_ payload: [UInt8]) -> [UInt8] {
        // ── Variant A: XOR van alle bytes erachter ────────────────────────
        // return payload + [payload.reduce(UInt8(0)) { $0 ^ $1 }]

        // ── Variant B: som modulo 256 erachter ────────────────────────────
        // return payload + [payload.reduce(UInt8(0)) { $0 &+ $1 }]

        // ── Variant C: som modulo 256, twee-complement ────────────────────
        // return payload + [UInt8(0) &- payload.reduce(UInt8(0)) { $0 &+ $1 }]

        // ── Standaard: onveranderd versturen ──────────────────────────────
        return payload
    }

    // ══════════════════════════════════════════════════════════════════════
    // MARK: - 5. BEVESTIGING HERKENNEN
    // ══════════════════════════════════════════════════════════════════════

    /// Bytes die in het antwoord van de scooter moeten voorkomen om het als
    /// "gelukt" te tellen. Laat leeg als je het antwoordformaat nog niet kent.
    ///
    ///     static let ackMatchBytes: [UInt8] = [0x01, 0x00]
    ///
    static let ackMatchBytes: [UInt8] = []

    /// Op welke positie in het antwoord `ackMatchBytes` moet staan.
    /// `0` = helemaal vooraan. Zet op `nil` om ergens in het bericht te zoeken.
    static let ackMatchOffset: Int? = 0

    /// Als je het antwoordformaat nog niet kent, maar de notify-UUID wél:
    /// zet dit op `true` en dan telt élk bericht dat de scooter binnen de
    /// timeout terugstuurt als bevestiging. Handig om te zien dát hij reageert,
    /// maar minder betrouwbaar dan `ackMatchBytes` invullen.
    static let anyNotificationCountsAsAck: Bool = false

    /// Hoe lang de app op een antwoord wacht voordat hij "verstuurd, geen
    /// bevestiging ontvangen" toont.
    static let ackTimeout: TimeInterval = 3.0

    // ══════════════════════════════════════════════════════════════════════
    // MARK: - 6. OVERIG
    // ══════════════════════════════════════════════════════════════════════

    /// Hoe lang er gescand wordt voordat "scooter niet gevonden" verschijnt.
    static let scanTimeout: TimeInterval = 15.0

    /// Automatisch opnieuw verbinden als de verbinding wegvalt.
    static let autoReconnect: Bool = true
}

// ══════════════════════════════════════════════════════════════════════════
// MARK: - Hieronder niets meer aanpassen
// ══════════════════════════════════════════════════════════════════════════

extension BLEConfig {

    static var serviceUUID: CBUUID? { Self.uuid(from: serviceUUIDString) }
    static var writeCharacteristicUUID: CBUUID? { Self.uuid(from: writeCharacteristicUUIDString) }
    static var notifyCharacteristicUUID: CBUUID? { Self.uuid(from: notifyCharacteristicUUIDString) }

    /// Tolerant parsen: lege of onzinnige strings geven `nil` in plaats van
    /// een crash, zodat een half ingevulde config de app niet omlegt.
    private static func uuid(from raw: String) -> CBUUID? {
        let trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return nil }
        // CBUUID(string:) gooit een NSException bij ongeldige invoer, en die
        // kun je in Swift niet vangen. Daarom eerst zelf de vorm controleren.
        let hex = trimmed.replacingOccurrences(of: "-", with: "")
        let isHex = !hex.isEmpty && hex.allSatisfy(\.isHexDigit)
        guard isHex, hex.count == 4 || hex.count == 8 || hex.count == 32 else { return nil }
        return CBUUID(string: trimmed)
    }

    /// Wat er nog ontbreekt voordat de app daadwerkelijk kan schakelen.
    /// Wordt op het beginscherm getoond zolang de lijst niet leeg is.
    static var blockingIssues: [String] {
        var issues: [String] = []
        if writeCharacteristicUUID == nil {
            issues.append("write-characteristic-UUID ontbreekt (BLEConfig, sectie 2)")
        }
        if safeModeOnBytes.isEmpty {
            issues.append("safe-mode command-bytes ontbreken (BLEConfig, sectie 3)")
        }
        if deviceNameFilters.isEmpty && serviceUUID == nil {
            issues.append("apparaatnaam óf service-UUID ontbreekt (BLEConfig, sectie 1 of 2)")
        }
        return issues
    }

    /// Niet-blokkerend, maar wel het vermelden waard.
    static var warnings: [String] {
        var warnings: [String] = []
        if notifyCharacteristicUUID == nil {
            warnings.append("Geen notify-UUID: de app toont \"verstuurd\" zonder echte bevestiging.")
        } else if ackMatchBytes.isEmpty && !anyNotificationCountsAsAck {
            warnings.append("Geen ACK-bytes ingesteld: antwoorden worden gelogd maar niet als bevestiging geteld.")
        }
        if !serviceUUIDString.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty && serviceUUID == nil {
            warnings.append("service-UUID is ingevuld maar onleesbaar — controleer het formaat.")
        }
        if !writeCharacteristicUUIDString.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty && writeCharacteristicUUID == nil {
            warnings.append("write-UUID is ingevuld maar onleesbaar — controleer het formaat.")
        }
        if !notifyCharacteristicUUIDString.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty && notifyCharacteristicUUID == nil {
            warnings.append("notify-UUID is ingevuld maar onleesbaar — controleer het formaat.")
        }
        return warnings
    }

    static var isReadyToSend: Bool { blockingIssues.isEmpty }

    /// Bepaalt of een gevonden apparaat de Kukirin is.
    static func matches(advertisedName: String?) -> Bool {
        guard !deviceNameFilters.isEmpty else {
            // Geen naamfilter: dan vertrouwen we volledig op het servicefilter
            // dat al bij het scannen is meegegeven.
            return serviceUUID != nil
        }
        guard let name = advertisedName?.lowercased(), !name.isEmpty else { return false }
        return deviceNameFilters.contains { !$0.isEmpty && name.contains($0.lowercased()) }
    }

    /// Telt een binnengekomen notificatie als bevestiging?
    static func isAcknowledgement(_ bytes: [UInt8]) -> Bool {
        guard !ackMatchBytes.isEmpty else { return anyNotificationCountsAsAck }
        guard bytes.count >= ackMatchBytes.count else { return false }

        if let offset = ackMatchOffset {
            guard offset >= 0, bytes.count >= offset + ackMatchBytes.count else { return false }
            return Array(bytes[offset ..< offset + ackMatchBytes.count]) == ackMatchBytes
        }

        // offset == nil: overal in het bericht zoeken.
        let window = ackMatchBytes.count
        for start in 0 ... (bytes.count - window) where Array(bytes[start ..< start + window]) == ackMatchBytes {
            return true
        }
        return false
    }
}
