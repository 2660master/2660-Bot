//
//  DiagnosticsView.swift
//  KukirinSafeMode
//
//  Hulpscherm om de BLE-gegevens van de scooter te achterhalen zolang
//  BLEConfig.swift nog niet is ingevuld. Zit achter het tandwiel-icoon, zodat
//  het hoofdscherm simpel blijft.
//
//  Wat je hier kunt:
//   • zien welke apparaten in de buurt adverteren (namen + service-UUIDs)
//   • handmatig verbinden met een apparaat
//   • de volledige GATT-tabel van dat apparaat uitlezen (services +
//     characteristics + hun properties) — dit levert de UUIDs voor secties
//     1 en 2 van BLEConfig.swift
//   • alles als tekst kopiëren om op te sturen
//

import SwiftUI
import UIKit

struct DiagnosticsView: View {

    @ObservedObject var ble: ScooterBLEManager
    @Environment(\.dismiss) private var dismiss
    @State private var copiedFeedback = false

    var body: some View {
        NavigationStack {
            List {
                configSection
                devicesSection
                gattSection
                logSection
                actionsSection
            }
            .navigationTitle("Diagnose")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Klaar") { dismiss() }
                }
            }
            .overlay(alignment: .bottom) {
                if copiedFeedback {
                    Text("Gekopieerd naar klembord")
                        .font(.footnote)
                        .padding(.horizontal, 14)
                        .padding(.vertical, 8)
                        .background(Capsule().fill(.thinMaterial))
                        .padding(.bottom, 24)
                        .transition(.opacity)
                }
            }
        }
    }

    // MARK: - Secties

    private var configSection: some View {
        Section("Configuratie") {
            configRow("Service-UUID", BLEConfig.serviceUUIDString)
            configRow("Write-UUID", BLEConfig.writeCharacteristicUUIDString)
            configRow("Notify-UUID", BLEConfig.notifyCharacteristicUUIDString)
            configRow("Naamfilter", BLEConfig.deviceNameFilters.joined(separator: ", "))
            configRow("Safe-mode bytes", hex(BLEConfig.safeModeOnBytes))

            ForEach(BLEConfig.blockingIssues, id: \.self) { issue in
                Label(issue, systemImage: "exclamationmark.triangle.fill")
                    .font(.caption)
                    .foregroundStyle(.orange)
            }
            ForEach(BLEConfig.warnings, id: \.self) { warning in
                Label(warning, systemImage: "info.circle")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
        }
    }

    private var devicesSection: some View {
        Section {
            if ble.discovered.isEmpty {
                Text(ble.state.isBusy ? "Zoeken…" : "Nog geen apparaten gezien.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
            ForEach(ble.discovered) { device in
                Button {
                    ble.connect(to: device.id)
                } label: {
                    VStack(alignment: .leading, spacing: 3) {
                        HStack {
                            Text(device.name).font(.callout.weight(.medium))
                            Spacer()
                            Text("\(device.rssi) dBm")
                                .font(.caption2)
                                .foregroundStyle(.secondary)
                        }
                        Text(device.id.uuidString)
                            .font(.system(.caption2, design: .monospaced))
                            .foregroundStyle(.secondary)
                        if !device.advertisedServices.isEmpty {
                            Text(device.advertisedServices.joined(separator: ", "))
                                .font(.system(.caption2, design: .monospaced))
                                .foregroundStyle(.blue)
                        }
                    }
                }
                .buttonStyle(.plain)
            }
        } header: {
            Text("Gevonden apparaten")
        } footer: {
            Text("Tik op een apparaat om er handmatig mee te verbinden. Daarna verschijnt de GATT-tabel hieronder.")
        }
    }

    private var gattSection: some View {
        Section {
            if ble.gattDump.isEmpty {
                Text("Verbind eerst met een apparaat.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
            ForEach(Array(ble.gattDump.enumerated()), id: \.offset) { _, line in
                Text(line)
                    .font(.system(.caption2, design: .monospaced))
                    .textSelection(.enabled)
            }
        } header: {
            Text("GATT van verbonden apparaat")
        } footer: {
            Text("De characteristic met WRITE of WRITE_NO_RESPONSE is je write-UUID. Die met NOTIFY of INDICATE is je notify-UUID.")
        }
    }

    private var logSection: some View {
        Section("Log") {
            if ble.log.isEmpty {
                Text("Leeg.").font(.caption).foregroundStyle(.secondary)
            }
            ForEach(Array(ble.log.reversed())) { line in
                Text(line.text)
                    .font(.system(.caption2, design: .monospaced))
                    .textSelection(.enabled)
            }
        }
    }

    private var actionsSection: some View {
        Section {
            Button {
                UIPasteboard.general.string = ble.diagnosticsReport()
                withAnimation { copiedFeedback = true }
                DispatchQueue.main.asyncAfter(deadline: .now() + 2) {
                    withAnimation { copiedFeedback = false }
                }
            } label: {
                Label("Kopieer volledig rapport", systemImage: "doc.on.doc")
            }

            Button {
                ble.retry()
            } label: {
                Label("Opnieuw scannen", systemImage: "arrow.clockwise")
            }

            Button(role: .destructive) {
                ble.forgetDevice()
            } label: {
                Label("Vergeet opgeslagen apparaat", systemImage: "trash")
            }

            Button {
                ble.clearLog()
            } label: {
                Label("Log wissen", systemImage: "xmark.circle")
            }
        }
    }

    // MARK: - Hulpjes

    private func configRow(_ title: String, _ value: String) -> some View {
        HStack(alignment: .firstTextBaseline) {
            Text(title)
                .font(.caption)
                .foregroundStyle(.secondary)
            Spacer()
            Text(value.isEmpty ? "niet ingevuld" : value)
                .font(.system(.caption2, design: .monospaced))
                .foregroundStyle(value.isEmpty ? .orange : .primary)
                .multilineTextAlignment(.trailing)
                .textSelection(.enabled)
        }
    }

    private func hex(_ bytes: [UInt8]) -> String {
        bytes.map { String(format: "%02X", $0) }.joined(separator: " ")
    }
}
