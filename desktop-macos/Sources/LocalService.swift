import Foundation
import Security

final class LocalService {
    let home: URL
    let resourcesURL: URL
    let sessionToken: String

    var onStageChanged: ((String) -> Void)?
    var onStopped: (() -> Void)?

    private let signingKey: String
    private var process: Process?
    private var stdinPipe: Pipe?
    private var stdoutPipe: Pipe?
    private var stderrPipe: Pipe?
    private let lock = NSLock()
    private var isStopped = false
    private var started = false

    var stopped: Bool {
        lock.lock()
        defer { lock.unlock() }
        return isStopped
    }

    init() throws {
        let fm = FileManager.default
        if let envHome = ProcessInfo.processInfo.environment["LIXI_DESKTOP_HOME"]?.trimmingCharacters(in: .whitespacesAndNewlines),
           !envHome.isEmpty {
            self.home = URL(fileURLWithPath: envHome, isDirectory: true).standardizedFileURL
        } else {
            let appSupport = try fm.url(
                for: .applicationSupportDirectory,
                in: .userDomainMask,
                appropriateFor: nil,
                create: true
            )
            self.home = appSupport.appendingPathComponent("LixiStudy", isDirectory: true)
        }
        try fm.createDirectory(at: self.home, withIntermediateDirectories: true)

        if let res = Bundle.main.resourceURL {
            self.resourcesURL = res
        } else {
            let exeDir = URL(fileURLWithPath: CommandLine.arguments[0]).deletingLastPathComponent()
            self.resourcesURL = exeDir.appendingPathComponent("../Resources", isDirectory: true).standardizedFileURL
        }

        self.signingKey = try LocalService.loadOrCreateSigningKey(home: self.home)
        self.sessionToken = LocalService.randomToken(byteCount: 40)
    }

    func start(completion: @escaping (Result<String, Error>) -> Void) {
        let pythonURL = resourcesURL.appendingPathComponent("runtime/bin/python3")
        let serverURL = resourcesURL.appendingPathComponent("backend/server.py")
        let backendDir = resourcesURL.appendingPathComponent("backend")

        guard FileManager.default.isExecutableFile(atPath: pythonURL.path) else {
            completion(.failure(NSError(domain: "LixiStudy", code: 1, userInfo: [
                NSLocalizedDescriptionKey: "缺少内置 Python 运行时（runtime/bin/python3）。"
            ])))
            return
        }
        guard FileManager.default.fileExists(atPath: serverURL.path) else {
            completion(.failure(NSError(domain: "LixiStudy", code: 2, userInfo: [
                NSLocalizedDescriptionKey: "缺少本机服务脚本（backend/server.py）。"
            ])))
            return
        }

        let proc = Process()
        proc.executableURL = pythonURL
        proc.arguments = ["-B", "-X", "utf8", serverURL.path, home.path]
        proc.currentDirectoryURL = resourcesURL

        var env = ProcessInfo.processInfo.environment
        env["PYTHONPATH"] = backendDir.path
        env["PYTHONUTF8"] = "1"
        env["LIXI_DESKTOP_WEB_DIR"] = resourcesURL.appendingPathComponent("web").path
        proc.environment = env

        let inPipe = Pipe()
        let outPipe = Pipe()
        let errPipe = Pipe()
        proc.standardInput = inPipe
        proc.standardOutput = outPipe
        proc.standardError = errPipe

        self.process = proc
        self.stdinPipe = inPipe
        self.stdoutPipe = outPipe
        self.stderrPipe = errPipe

        var completed = false
        let finishOnce: (Result<String, Error>) -> Void = { result in
            self.lock.lock()
            let already = completed
            completed = true
            self.lock.unlock()
            if !already {
                DispatchQueue.main.async { completion(result) }
            }
        }

        proc.terminationHandler = { [weak self] p in
            guard let self = self else { return }
            self.lock.lock()
            self.isStopped = true
            let wasStarted = self.started
            self.lock.unlock()
            if !wasStarted {
                let errData = errPipe.fileHandleForReading.readDataToEndOfFile()
                let errMsg = String(data: errData, encoding: .utf8)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
                let suffix = errMsg.isEmpty ? "（退出码 \(p.terminationStatus)）" : "：\(errMsg.prefix(240))"
                finishOnce(.failure(NSError(domain: "LixiStudy", code: Int(p.terminationStatus), userInfo: [
                    NSLocalizedDescriptionKey: "本机服务启动失败\(suffix)"
                ])))
            } else {
                DispatchQueue.main.async { self.onStopped?() }
            }
        }

        do {
            try proc.run()
        } catch {
            finishOnce(.failure(error))
            return
        }

        // Deliver secrets strictly via anonymous stdin pipe (never argv/env).
        if let payload = "\(signingKey)\n\(sessionToken)\n".data(using: .utf8) {
            inPipe.fileHandleForWriting.write(payload)
        }

        // Read handshake lines asynchronously from stdout.
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            guard let self = self else { return }
            let handle = outPipe.fileHandleForReading
            var buffer = Data()
            while true {
                let chunk = handle.availableData
                if chunk.isEmpty {
                    finishOnce(.failure(NSError(domain: "LixiStudy", code: 3, userInfo: [
                        NSLocalizedDescriptionKey: "本机服务在就绪前提前退出。"
                    ])))
                    return
                }
                buffer.append(chunk)
                while let newlineRange = buffer.range(of: Data([0x0A])) {
                    let lineData = buffer.subdata(in: buffer.startIndex..<newlineRange.lowerBound)
                    buffer.removeSubrange(buffer.startIndex...newlineRange.lowerBound)
                    let line = (String(data: lineData, encoding: .utf8) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
                    if line.hasPrefix("STAGE ") {
                        let stage = String(line.dropFirst(6)).trimmingCharacters(in: .whitespaces)
                        if !stage.isEmpty {
                            DispatchQueue.main.async { self.onStageChanged?(stage) }
                        }
                    } else if line.hasPrefix("READY ") {
                        let portStr = String(line.dropFirst(6)).trimmingCharacters(in: .whitespaces)
                        if let port = Int(portStr), port > 0 {
                            self.lock.lock()
                            self.started = true
                            self.lock.unlock()
                            finishOnce(.success("http://127.0.0.1:\(port)"))
                            return
                        }
                    }
                }
            }
        }
    }

    func stop() {
        if let inPipe = stdinPipe {
            try? inPipe.fileHandleForWriting.close()
            stdinPipe = nil
        }
        guard let proc = process else { return }
        if proc.isRunning {
            let deadline = Date().addingTimeInterval(5.0)
            while proc.isRunning && Date() < deadline {
                Thread.sleep(forTimeInterval: 0.05)
            }
            if proc.isRunning {
                proc.terminate()
            }
        }
        process = nil
    }

    private static func loadOrCreateSigningKey(home: URL) throws -> String {
        let fm = FileManager.default
        let keyFile = home.appendingPathComponent("session.key")
        if fm.fileExists(atPath: keyFile.path),
           let existing = try? String(contentsOf: keyFile, encoding: .utf8)
            .trimmingCharacters(in: .whitespacesAndNewlines),
           existing.count >= 40 {
            try? fm.setAttributes([.posixPermissions: 0o600], ofItemAtPath: keyFile.path)
            return existing
        }
        let fresh = randomToken(byteCount: 48)
        let data = Data((fresh + "\n").utf8)
        try data.write(to: keyFile, options: .atomic)
        try? fm.setAttributes([.posixPermissions: 0o600], ofItemAtPath: keyFile.path)
        return fresh
    }

    static func randomToken(byteCount: Int) -> String {
        var bytes = [UInt8](repeating: 0, count: byteCount)
        let status = SecRandomCopyBytes(kSecRandomDefault, byteCount, &bytes)
        if status != errSecSuccess {
            for i in 0..<byteCount { bytes[i] = UInt8.random(in: 0...255) }
        }
        return Data(bytes).base64EncodedString()
            .replacingOccurrences(of: "+", with: "-")
            .replacingOccurrences(of: "/", with: "_")
            .replacingOccurrences(of: "=", with: "")
    }
}
