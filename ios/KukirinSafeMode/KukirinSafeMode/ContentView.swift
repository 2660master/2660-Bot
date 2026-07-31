//
//  ContentView.swift
//  KukirinSafeMode
//
//  Het hoofdscherm: verbindingsstatus + één grote knop. Meer niet.
//

import SwiftUI
import UIKit

struct ContentView: View {

    @StateObject private var ble = ScooterBLEManager()
    @State private var showDiagnostics = false

    var body: some View {
        ZStack {
            Color(.systemBackground).ignoresSafeArea()

            VStack(spacing: 32) {
                header

                if !BLEConfig.isReadyToSend {
                    configurationCard
                }

                Spacer()

                statusPill

                safeModeButton

                if !BLEConfig.safeModeOffBytes.isEmpty {
                    Button("Safe mode uit") {
                        ble.sendSafeMode(on: false)
                    }
                    .font(.callout)
                    .foregroundStyle(.secondary)
                    .disabled(!ble.state.isReady)
                }

                outcomeLine
                    .frame(minHeight: 44)

                Spacer()

                if shouldOfferRetry {
                    Button("Opnieuw zoeken") { ble.retry() }
                        .font(.callout.weight(.medium))
                }
            }
            .padding(24)
        }
        .onAppear { ble.start() }
        .sheet(isPresented: $showDiagnostics) {
            DiagnosticsView(ble: ble)
        }
    }

    // MARK: - Onderdelen

    private var header: some View {
        HStack {
            Text("Kukirin G2")
                .font(.headline)
                .foregroundStyle(.secondary)
            Spacer()
            Button {
                showDiagnostics = true
            } label: {
                Image(systemName: "gearshape")
                    .font(.title3)
                    .foregroundStyle(.secondary)
            }
            .accessibilityLabel("Diagnose")
        }
    }

    private var statusPill: some View {
        HStack(spacing: 10) {
            Circle()
                .fill(statusColor)
                .frame(width: 10, height: 10)
            Text(ble.state.label)
                .font(.subheadline)
                .foregroundStyle(.secondary)
            if ble.state.isBusy {
                ProgressView().controlSize(.small)
            }
        }
    }

    private var safeModeButton: some View {
        Button {
            ble.sendSafeMode(on: true)
        } label: {
            VStack(spacing: 6) {
                Image(systemName: "tortoise.fill")
                    .font(.system(size: 44))
                Text("Safe mode aan")
                    .font(.title2.weight(.semibold))
                Text("25 km/u")
                    .font(.footnote)
                    .opacity(0.8)
            }
            .foregroundStyle(.white)
            .frame(width: 220, height: 220)
            .background(
                Circle().fill(buttonEnabled ? Color.accentColor : Color.gray.opacity(0.4))
            )
            .overlay(
                Circle().stroke(Color.white.opacity(0.25), lineWidth: 2)
            )
        }
        .buttonStyle(.plain)
        .disabled(!buttonEnabled)
        .animation(.easeInOut(duration: 0.2), value: buttonEnabled)
        .accessibilityLabel("Safe mode aanzetten")
    }

    @ViewBuilder
    private var outcomeLine: some View {
        switch ble.outcome {
        case .idle:
            EmptyView()
        case .sending:
            Label("Versturen…", systemImage: "arrow.up.circle")
                .foregroundStyle(.secondary)
        case .awaitingAck:
            Label("Wachten op bevestiging…", systemImage: "clock")
                .foregroundStyle(.secondary)
        case .confirmed(let detail):
            VStack(spacing: 4) {
                Label("Safe mode bevestigd", systemImage: "checkmark.circle.fill")
                    .font(.headline)
                    .foregroundStyle(.green)
                Text(detail)
                    .font(.caption2)
                    .foregroundStyle(.secondary)
            }
            .multilineTextAlignment(.center)
        case .sentUnconfirmed(let detail):
            VStack(spacing: 4) {
                Label("Verstuurd", systemImage: "paperplane.fill")
                    .font(.headline)
                    .foregroundStyle(.orange)
                Text(detail)
                    .font(.caption2)
                    .foregroundStyle(.secondary)
            }
            .multilineTextAlignment(.center)
        case .failed(let message):
            VStack(spacing: 4) {
                Label("Mislukt", systemImage: "xmark.circle.fill")
                    .font(.headline)
                    .foregroundStyle(.red)
                Text(message)
                    .font(.caption2)
                    .foregroundStyle(.secondary)
            }
            .multilineTextAlignment(.center)
        }
    }

    /// Alleen zichtbaar zolang BLEConfig.swift nog niet is ingevuld.
    private var configurationCard: some View {
        VStack(alignment: .leading, spacing: 8) {
            Label("BLEConfig.swift is nog niet ingevuld", systemImage: "wrench.and.screwdriver.fill")
                .font(.subheadline.weight(.semibold))
            ForEach(BLEConfig.blockingIssues, id: \.self) { issue in
                Text("• \(issue)")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
            Button("Open Diagnose om de UUIDs uit te lezen") {
                showDiagnostics = true
            }
            .font(.caption.weight(.medium))
            .padding(.top, 2)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(14)
        .background(
            RoundedRectangle(cornerRadius: 12)
                .fill(Color.orange.opacity(0.12))
        )
    }

    // MARK: - Afgeleide waarden

    private var buttonEnabled: Bool {
        ble.state.isReady && BLEConfig.isReadyToSend && ble.outcome != .sending
    }

    private var statusColor: Color {
        switch ble.state {
        case .ready: return .green
        case .scanning, .connecting, .discovering: return .orange
        case .bluetoothOff, .unauthorized, .unsupported, .error, .notFound, .needsConfiguration: return .red
        case .idle: return .gray
        }
    }

    private var shouldOfferRetry: Bool {
        switch ble.state {
        case .notFound, .error, .idle, .needsConfiguration: return true
        default: return false
        }
    }
}

struct ContentView_Previews: PreviewProvider {
    static var previews: some View {
        ContentView()
    }
}
