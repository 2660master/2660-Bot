//
//  ScooterBLEManager.swift
//  KukirinSafeMode
//
//  Alle CoreBluetooth-logica: scannen, verbinden, characteristics zoeken,
//  commando's schrijven en antwoorden herkennen.
//
//  Hier hoef je niets aan te passen — alle instelbare waarden staan in
//  BLEConfig.swift.
//

import Combine
import CoreBluetooth
import Foundation

// MARK: - Statustypes

enum ConnectionState: Equatable {
    case bluetoothOff
    case unauthorized
    case unsupported
    case idle
    case scanning
    case connecting(String)
    case discovering(String)
    case ready(String)
    case notFound
    case needsConfiguration
    case error(String)

    var isReady: Bool {
        if case .ready = self { return true }
        return false
    }

    var isBusy: Bool {
        switch self {
        case .scanning, .connecting, .discovering: return true
        default: return false
        }
    }

    var label: String {
        switch self {
        case .bluetoothOff: return "Bluetooth staat uit"
        case .unauthorized: return "Geen Bluetooth-toestemming"
        case .unsupported: return "Bluetooth niet beschikbaar"
        case .idle: return "Niet verbonden"
        case .scanning: return "Zoeken naar scooter…"
        case .connecting(let name): return "Verbinden met \(name)…"
        case .discovering(let name): return "\(name) uitlezen…"
        case .ready(let name): return "Verbonden met \(name)"
        case .notFound: return "Scooter niet gevonden"
        case .needsConfiguration: return "Configuratie onvolledig"
        case .error(let message): return message
        }
    }
}

enum CommandOutcome: Equatable {
    case idle
    case sending
    case awaitingAck
    case confirmed(String)
    case sentUnconfirmed(String)
    case failed(String)
}

struct LogLine: Identifiable, Equatable {
    let id = UUID()
    let timestamp = Date()
    let text: String
}

struct DiscoveredDevice: Identifiable, Equatable {
    let id: UUID
    let name: String
    let rssi: Int
    let advertisedServices: [String]
}

// MARK: - Manager

/// Alle CoreBluetooth-callbacks komen binnen op de main queue (zie de
/// `CBCentralManager`-init hieronder), dus `@Published` bijwerken is veilig
/// zonder extra hops.
final class ScooterBLEManager: NSObject, ObservableObject {

    @Published private(set) var state: ConnectionState = .idle
    @Published private(set) var outcome: CommandOutcome = .idle
    @Published private(set) var log: [LogLine] = []
    @Published private(set) var discovered: [DiscoveredDevice] = []
    @Published private(set) var gattDump: [String] = []

    private var central: CBCentralManager!
    private var peripheral: CBPeripheral?
    private var writeCharacteristic: CBCharacteristic?
    private var notifyCharacteristic: CBCharacteristic?

    private var scanTimer: Timer?
    private var ackTimer: Timer?

    /// CoreBluetooth geeft alleen resultaten terug voor peripherals waarnaar je
    /// zelf een sterke referentie aanhoudt; zonder deze map worden gevonden
    /// apparaten weggegooid voordat je erop kunt tikken.
    private var discoveredPeripherals: [UUID: CBPeripheral] = [:]

    /// Onderscheidt het schrijfresultaat van de knop van dat van de
    /// handshake-commando's, die op hetzelfde delegate-callback binnenkomen.
    private var awaitingUserWriteResult = false

    private let knownPeripheralKey = "kukirin.knownPeripheralIdentifier"
    private var knownPeripheralID: UUID? {
        get {
            guard let raw = UserDefaults.standard.string(forKey: knownPeripheralKey) else { return nil }
            return UUID(uuidString: raw)
        }
        set {
            if let newValue {
                UserDefaults.standard.set(newValue.uuidString, forKey: knownPeripheralKey)
            } else {
                UserDefaults.standard.removeObject(forKey: knownPeripheralKey)
            }
        }
    }

    override init() {
        super.init()
        central = CBCentralManager(delegate: self, queue: .main)
    }

    // MARK: - Publieke acties

    /// Wordt aangeroepen als de app opent en vanuit de "opnieuw proberen"-knop.
    func start() {
        guard central.state == .poweredOn else { return }
        guard !state.isReady else { return }
        connectToKnownOrScan()
    }

    func retry() {
        stopScan()
        disconnect()
        outcome = .idle
        // Moet vóór start(): die slaat een herstart over zolang de status nog
        // op .ready staat, en didDisconnectPeripheral komt pas later langs.
        state = .idle
        start()
    }

    /// Verstuurt het safe-mode-commando.
    func sendSafeMode(on: Bool) {
        let payload = on ? BLEConfig.safeModeOnBytes : BLEConfig.safeModeOffBytes

        guard !payload.isEmpty else {
            outcome = .failed("Geen command-bytes ingevuld in BLEConfig.")
            return
        }
        guard let peripheral, let characteristic = writeCharacteristic else {
            outcome = .failed("Niet verbonden met de scooter.")
            return
        }

        let bytes = BLEConfig.finalize(payload)
        outcome = .sending
        append("→ schrijf \(hex(bytes)) naar \(characteristic.uuid.uuidString)")

        // Zonder deze vlag zou het schrijfresultaat van een handshake-commando
        // óók als "knop gelukt" worden gelezen, en dan springt het scherm al op
        // groen zodra er verbinding is.
        awaitingUserWriteResult = (BLEConfig.writeType == .withResponse)
        peripheral.writeValue(Data(bytes), for: characteristic, type: BLEConfig.writeType)

        // Bij .withoutResponse komt didWriteValueFor nooit langs, dus daar is
        // het versturen zelf het enige signaal dat we krijgen.
        if BLEConfig.writeType == .withoutResponse {
            handleWriteCompleted(error: nil)
        }
    }

    /// Handmatig een apparaat kiezen vanuit het diagnosescherm.
    func connect(to deviceID: UUID) {
        // Eerst uit de eigen scanresultaten; `retrievePeripherals` is de
        // terugvaloptie voor apparaten die iOS nog uit een eerdere sessie kent.
        let target = discoveredPeripherals[deviceID]
            ?? central.retrievePeripherals(withIdentifiers: [deviceID]).first
        guard let target else {
            append("Apparaat \(deviceID.uuidString) niet meer beschikbaar.")
            return
        }
        stopScan()
        knownPeripheralID = deviceID
        connect(to: target)
    }

    /// Vergeet het opgeslagen apparaat, zodat de volgende start weer scant.
    func forgetDevice() {
        knownPeripheralID = nil
        disconnect()
        append("Opgeslagen apparaat gewist.")
        state = .idle
        start()
    }

    func clearLog() {
        log.removeAll()
    }

    /// Alles in één tekstblok — handig om te kopiëren en op te sturen.
    func diagnosticsReport() -> String {
        var lines: [String] = []
        lines.append("=== Kukirin Safe Mode — diagnoserapport ===")
        lines.append("Status: \(state.label)")
        lines.append("")
        lines.append("--- Config ---")
        lines.append("service:  \(BLEConfig.serviceUUIDString.isEmpty ? "(leeg)" : BLEConfig.serviceUUIDString)")
        lines.append("write:    \(BLEConfig.writeCharacteristicUUIDString.isEmpty ? "(leeg)" : BLEConfig.writeCharacteristicUUIDString)")
        lines.append("notify:   \(BLEConfig.notifyCharacteristicUUIDString.isEmpty ? "(leeg)" : BLEConfig.notifyCharacteristicUUIDString)")
        lines.append("namen:    \(BLEConfig.deviceNameFilters.isEmpty ? "(leeg)" : BLEConfig.deviceNameFilters.joined(separator: ", "))")
        lines.append("on-bytes: \(BLEConfig.safeModeOnBytes.isEmpty ? "(leeg)" : hex(BLEConfig.safeModeOnBytes))")
        lines.append("")
        lines.append("--- Gevonden apparaten ---")
        lines.append(discovered.isEmpty ? "(geen)" : discovered
            .map { "\($0.name)  rssi \($0.rssi)  id \($0.id.uuidString)  services: \($0.advertisedServices.joined(separator: ",").ifEmpty("-"))" }
            .joined(separator: "\n"))
        lines.append("")
        lines.append("--- GATT van verbonden apparaat ---")
        lines.append(gattDump.isEmpty ? "(nog niets uitgelezen)" : gattDump.joined(separator: "\n"))
        lines.append("")
        lines.append("--- Log ---")
        let formatter = DateFormatter()
        formatter.dateFormat = "HH:mm:ss.SSS"
        lines.append(log.map { "\(formatter.string(from: $0.timestamp))  \($0.text)" }.joined(separator: "\n"))
        return lines.joined(separator: "\n")
    }

    // MARK: - Verbindingsflow

    private func connectToKnownOrScan() {
        // 1. Eerder gekoppeld apparaat? Dan direct verbinden, zonder scannen.
        if let knownID = knownPeripheralID,
           let known = central.retrievePeripherals(withIdentifiers: [knownID]).first {
            append("Bekend apparaat gevonden: \(known.name ?? knownID.uuidString)")
            connect(to: known)
            return
        }

        // 2. Al door iOS verbonden (bijv. via een andere app)? Overnemen.
        if let serviceUUID = BLEConfig.serviceUUID,
           let alreadyConnected = central.retrieveConnectedPeripherals(withServices: [serviceUUID]).first {
            append("Reeds verbonden apparaat overgenomen: \(alreadyConnected.name ?? "onbekend")")
            connect(to: alreadyConnected)
            return
        }

        // 3. Anders scannen.
        startScan()
    }

    private func startScan() {
        guard central.state == .poweredOn else { return }

        discovered.removeAll()
        discoveredPeripherals.removeAll()

        let services = BLEConfig.serviceUUID.map { [$0] }
        central.scanForPeripherals(
            withServices: services,
            options: [CBCentralManagerScanOptionAllowDuplicatesKey: false]
        )

        state = .scanning
        if let filter = services {
            append("Scannen gestart op service \(filter.map(\.uuidString).joined(separator: ", "))")
        } else {
            append("Scannen gestart (zonder servicefilter)")
        }

        scanTimer?.invalidate()
        scanTimer = Timer.scheduledTimer(withTimeInterval: BLEConfig.scanTimeout, repeats: false) { [weak self] _ in
            self?.handleScanTimeout()
        }
    }

    private func handleScanTimeout() {
        guard state.isBusy else { return }
        stopScan()
        if BLEConfig.deviceNameFilters.isEmpty && BLEConfig.serviceUUID == nil {
            state = .needsConfiguration
            append("Scan afgelopen. Geen naamfilter en geen service-UUID ingesteld, dus er is niets om automatisch te kiezen. Open Diagnose om handmatig te verbinden.")
        } else {
            state = .notFound
            append("Scan afgelopen: geen passend apparaat gevonden.")
        }
    }

    private func stopScan() {
        scanTimer?.invalidate()
        scanTimer = nil
        if central?.isScanning == true {
            central.stopScan()
        }
    }

    private func connect(to target: CBPeripheral) {
        stopScan()
        peripheral = target
        target.delegate = self
        state = .connecting(displayName(for: target))
        central.connect(target, options: nil)
    }

    private func disconnect() {
        if let peripheral {
            central.cancelPeripheralConnection(peripheral)
        }
        peripheral = nil
        writeCharacteristic = nil
        notifyCharacteristic = nil
        gattDump.removeAll()
    }

    private func displayName(for peripheral: CBPeripheral) -> String {
        let name = peripheral.name?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        return name.isEmpty ? "scooter" : name
    }

    // MARK: - Schrijven en bevestigen

    private func handleWriteCompleted(error: Error?) {
        if let error {
            outcome = .failed("Versturen mislukt: \(error.localizedDescription)")
            append("✗ write-fout: \(error.localizedDescription)")
            return
        }

        append("✓ commando verstuurd")

        // Alleen op een antwoord wachten als we ook echt een notify-kanaal
        // hebben én we weten hoe een antwoord eruitziet.
        let canDetectAck = notifyCharacteristic != nil
            && (!BLEConfig.ackMatchBytes.isEmpty || BLEConfig.anyNotificationCountsAsAck)

        guard canDetectAck else {
            outcome = .sentUnconfirmed("Commando verstuurd naar de scooter.")
            return
        }

        outcome = .awaitingAck
        ackTimer?.invalidate()
        ackTimer = Timer.scheduledTimer(withTimeInterval: BLEConfig.ackTimeout, repeats: false) { [weak self] _ in
            guard let self, self.outcome == .awaitingAck else { return }
            self.outcome = .sentUnconfirmed("Verstuurd, maar geen bevestiging ontvangen.")
            self.append("⚠︎ geen bevestiging binnen \(BLEConfig.ackTimeout) s")
        }
    }

    private func sendHandshakeIfNeeded() {
        guard !BLEConfig.handshakeBytes.isEmpty,
              let peripheral, let characteristic = writeCharacteristic else { return }

        for (index, command) in BLEConfig.handshakeBytes.enumerated() {
            let bytes = BLEConfig.finalize(command)
            let delay = Double(index) * BLEConfig.handshakeDelay
            DispatchQueue.main.asyncAfter(deadline: .now() + delay) { [weak self] in
                guard let self, self.peripheral === peripheral else { return }
                self.append("→ handshake \(index + 1)/\(BLEConfig.handshakeBytes.count): \(self.hex(bytes))")
                peripheral.writeValue(Data(bytes), for: characteristic, type: BLEConfig.writeType)
            }
        }
    }

    // MARK: - Hulpjes

    private func append(_ text: String) {
        log.append(LogLine(text: text))
        if log.count > 300 {
            log.removeFirst(log.count - 300)
        }
    }

    fileprivate func hex(_ bytes: [UInt8]) -> String {
        bytes.map { String(format: "%02X", $0) }.joined(separator: " ")
    }
}

// MARK: - CBCentralManagerDelegate

extension ScooterBLEManager: CBCentralManagerDelegate {

    func centralManagerDidUpdateState(_ central: CBCentralManager) {
        switch central.state {
        case .poweredOn:
            append("Bluetooth aan.")
            connectToKnownOrScan()
        case .poweredOff:
            state = .bluetoothOff
        case .unauthorized:
            state = .unauthorized
        case .unsupported:
            state = .unsupported
        case .resetting, .unknown:
            state = .idle
        @unknown default:
            state = .idle
        }
    }

    func centralManager(
        _ central: CBCentralManager,
        didDiscover peripheral: CBPeripheral,
        advertisementData: [String: Any],
        rssi RSSI: NSNumber
    ) {
        let advertisedName = (advertisementData[CBAdvertisementDataLocalNameKey] as? String) ?? peripheral.name
        let serviceUUIDs = (advertisementData[CBAdvertisementDataServiceUUIDsKey] as? [CBUUID])?
            .map(\.uuidString) ?? []

        discoveredPeripherals[peripheral.identifier] = peripheral

        let device = DiscoveredDevice(
            id: peripheral.identifier,
            name: advertisedName?.trimmingCharacters(in: .whitespacesAndNewlines).ifEmpty("(naamloos)") ?? "(naamloos)",
            rssi: RSSI.intValue,
            advertisedServices: serviceUUIDs
        )

        if let index = discovered.firstIndex(where: { $0.id == device.id }) {
            discovered[index] = device
        } else {
            discovered.append(device)
            append("Gevonden: \(device.name) (rssi \(device.rssi))")
        }

        guard BLEConfig.matches(advertisedName: advertisedName) else { return }
        // didDiscover kan meerdere keren vuren voordat stopScan effect heeft;
        // zonder deze check verbinden we twee keer met hetzelfde apparaat.
        guard self.peripheral == nil else { return }
        append("Match op filter → verbinden met \(device.name)")
        knownPeripheralID = peripheral.identifier
        connect(to: peripheral)
    }

    func centralManager(_ central: CBCentralManager, didConnect peripheral: CBPeripheral) {
        let name = displayName(for: peripheral)
        append("Verbonden met \(name).")
        state = .discovering(name)
        gattDump.removeAll()
        // nil = alle services ophalen. Dat is wat trager, maar het maakt de
        // GATT-dump in Diagnose compleet, wat precies is wat je nodig hebt
        // zolang de UUIDs nog niet bekend zijn.
        let services = BLEConfig.serviceUUID.map { [$0] }
        peripheral.discoverServices(services)
    }

    func centralManager(
        _ central: CBCentralManager,
        didFailToConnect peripheral: CBPeripheral,
        error: Error?
    ) {
        let reason = error?.localizedDescription ?? "onbekende reden"
        append("✗ verbinden mislukt: \(reason)")
        guard self.peripheral === peripheral else { return }
        state = .error("Verbinden mislukt")
    }

    func centralManager(
        _ central: CBCentralManager,
        didDisconnectPeripheral peripheral: CBPeripheral,
        error: Error?
    ) {
        append("Verbinding verbroken\(error.map { ": \($0.localizedDescription)" } ?? ".")")

        // Hebben we dit apparaat zelf al losgelaten (retry / ander apparaat
        // gekozen), dan is deze callback achterhaald en mag hij de nieuwe
        // status niet overschrijven.
        guard self.peripheral === peripheral else { return }

        writeCharacteristic = nil
        notifyCharacteristic = nil
        ackTimer?.invalidate()
        awaitingUserWriteResult = false
        if outcome == .awaitingAck || outcome == .sending {
            outcome = .failed("Verbinding viel weg tijdens het versturen.")
        }

        guard BLEConfig.autoReconnect else {
            state = .idle
            return
        }
        state = .connecting(displayName(for: peripheral))
        append("Opnieuw verbinden…")
        central.connect(peripheral, options: nil)
    }
}

// MARK: - CBPeripheralDelegate

extension ScooterBLEManager: CBPeripheralDelegate {

    func peripheral(_ peripheral: CBPeripheral, didDiscoverServices error: Error?) {
        if let error {
            append("✗ services uitlezen mislukt: \(error.localizedDescription)")
            state = .error("Services uitlezen mislukt")
            return
        }

        let services = peripheral.services ?? []
        append("\(services.count) service(s) gevonden.")
        for service in services {
            gattDump.append("SERVICE \(service.uuid.uuidString)")
            peripheral.discoverCharacteristics(nil, for: service)
        }

        if services.isEmpty {
            state = .error("Geen services op dit apparaat")
        }
    }

    func peripheral(
        _ peripheral: CBPeripheral,
        didDiscoverCharacteristicsFor service: CBService,
        error: Error?
    ) {
        if let error {
            append("✗ characteristics van \(service.uuid.uuidString): \(error.localizedDescription)")
            return
        }

        for characteristic in service.characteristics ?? [] {
            gattDump.append("  CHAR \(characteristic.uuid.uuidString)  [\(propertyList(characteristic.properties))]")

            if let target = BLEConfig.writeCharacteristicUUID, characteristic.uuid.matches(target) {
                writeCharacteristic = characteristic
                append("Write-characteristic gevonden.")
            }
            if let target = BLEConfig.notifyCharacteristicUUID, characteristic.uuid.matches(target) {
                notifyCharacteristic = characteristic
                peripheral.setNotifyValue(true, for: characteristic)
                append("Notify-characteristic gevonden, notificaties aangezet.")
            }
        }

        // Pas beoordelen als álle services hun characteristics hebben geleverd.
        let allDiscovered = (peripheral.services ?? []).allSatisfy { $0.characteristics != nil }
        guard allDiscovered else { return }

        if writeCharacteristic != nil {
            state = .ready(displayName(for: peripheral))
            sendHandshakeIfNeeded()
        } else if BLEConfig.writeCharacteristicUUID == nil {
            state = .needsConfiguration
            append("Geen write-UUID ingesteld. Open Diagnose om te zien welke characteristics deze scooter heeft.")
        } else {
            state = .error("Write-characteristic niet gevonden op dit apparaat")
            append("✗ de ingestelde write-UUID zit niet op dit apparaat. Controleer BLEConfig sectie 2.")
        }
    }

    func peripheral(
        _ peripheral: CBPeripheral,
        didWriteValueFor characteristic: CBCharacteristic,
        error: Error?
    ) {
        guard awaitingUserWriteResult else {
            // Resultaat van een handshake-write: wel loggen, maar het mag de
            // status van de knop niet aanpassen.
            if let error {
                append("✗ handshake-write mislukt: \(error.localizedDescription)")
            }
            return
        }
        awaitingUserWriteResult = false
        handleWriteCompleted(error: error)
    }

    func peripheral(
        _ peripheral: CBPeripheral,
        didUpdateValueFor characteristic: CBCharacteristic,
        error: Error?
    ) {
        if let error {
            append("✗ notificatie-fout: \(error.localizedDescription)")
            return
        }
        guard let data = characteristic.value else { return }
        let bytes = [UInt8](data)
        append("← \(characteristic.uuid.uuidString): \(hex(bytes))")

        guard outcome == .awaitingAck, BLEConfig.isAcknowledgement(bytes) else { return }
        ackTimer?.invalidate()
        outcome = .confirmed("Scooter bevestigde: \(hex(bytes))")
        append("✓ bevestiging herkend")
    }

    func peripheral(
        _ peripheral: CBPeripheral,
        didUpdateNotificationStateFor characteristic: CBCharacteristic,
        error: Error?
    ) {
        if let error {
            append("✗ notificaties aanzetten mislukt: \(error.localizedDescription)")
        }
    }

    private func propertyList(_ properties: CBCharacteristicProperties) -> String {
        var names: [String] = []
        if properties.contains(.read) { names.append("READ") }
        if properties.contains(.write) { names.append("WRITE") }
        if properties.contains(.writeWithoutResponse) { names.append("WRITE_NO_RESPONSE") }
        if properties.contains(.notify) { names.append("NOTIFY") }
        if properties.contains(.indicate) { names.append("INDICATE") }
        return names.isEmpty ? "-" : names.joined(separator: ", ")
    }
}

// MARK: - Kleine hulpjes

extension String {
    /// Geeft `fallback` terug als de string leeg is.
    func ifEmpty(_ fallback: String) -> String {
        isEmpty ? fallback : self
    }
}

extension CBUUID {
    /// CoreBluetooth beschouwt `CBUUID(string: "FFE0")` en
    /// `CBUUID(string: "0000FFE0-0000-1000-8000-00805F9B34FB")` als *ongelijk*,
    /// hoewel ze hetzelfde attribuut aanduiden: `isEqual:` vergelijkt de ruwe
    /// bytes (2 versus 16). iOS rapporteert Bluetooth-SIG-UUIDs bovendien in de
    /// korte vorm, terwijl tools als nRF Connect vaak de lange vorm tonen.
    ///
    /// Zonder deze normalisatie zou je write-characteristic "niet gevonden"
    /// worden zodra je hem in de andere notatie in BLEConfig zet — een fout die
    /// er precies uitziet als een verkeerde UUID. Daarom vergelijken we altijd
    /// op de uitgeschreven 128-bit vorm.
    var normalizedString: String {
        let raw = uuidString.uppercased()
        switch raw.count {
        case 4: return "0000\(raw)-0000-1000-8000-00805F9B34FB"
        case 8: return "\(raw)-0000-1000-8000-00805F9B34FB"
        default: return raw
        }
    }

    func matches(_ other: CBUUID) -> Bool {
        normalizedString == other.normalizedString
    }
}
