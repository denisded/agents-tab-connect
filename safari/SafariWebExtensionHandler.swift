import Foundation
import SafariServices
import Darwin

// The packager substitutes the signing team. Only the extension and the local
// MCP process use this group. No tab contents are written to the file system.
final class SafariWebExtensionHandler: NSObject, NSExtensionRequestHandling {
    private let group = "TEAM_ID.agentsconnect"
    private let maxBytes = 2_000_000

    func beginRequest(with context: NSExtensionContext) {
        let response = NSExtensionItem()
        var reply: [String: Any] = ["error": "unavailable"]
        defer {
            response.userInfo = [SFExtensionMessageKey: reply]
            context.completeRequest(returningItems: [response], completionHandler: nil)
        }
        guard let item = context.inputItems.first as? NSExtensionItem,
              let message = item.userInfo?[SFExtensionMessageKey] as? [String: Any],
              let root = FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: group)
        else { return }
        let path = root.appendingPathComponent("ipc/mcp.sock").path
        if message["hello"] as? Bool == true {
            if path.utf8.count < 104 { reply = ["ok": true] }
            return
        }
        guard message["poll"] as? Bool == true ||
                (message["id"] is String && message["result"] is [String: Any]),
              JSONSerialization.isValidJSONObject(message),
              var frame = try? JSONSerialization.data(withJSONObject: message),
              frame.count < maxBytes else { return }
        frame.append(10)
        reply = exchange(path: path, frame: frame) ?? ["error": "unavailable"]
    }

    private func exchange(path: String, frame: Data) -> [String: Any]? {
        let fd = Darwin.socket(AF_UNIX, SOCK_STREAM, 0)
        guard fd >= 0 else { return nil }
        let handle = FileHandle(fileDescriptor: fd, closeOnDealloc: true)
        defer { try? handle.close() }
        var timeout = timeval(tv_sec: 3, tv_usec: 0)
        var one: Int32 = 1
        let size = socklen_t(MemoryLayout<timeval>.size)
        guard setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, size) == 0,
              setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &timeout, size) == 0,
              setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &one, socklen_t(MemoryLayout<Int32>.size)) == 0
        else { return nil }

        var address = sockaddr_un()
        address.sun_family = sa_family_t(AF_UNIX)
        let bytes = path.utf8CString
        guard bytes.count <= MemoryLayout.size(ofValue: address.sun_path) else { return nil }
        withUnsafeMutableBytes(of: &address.sun_path) { $0.copyBytes(from: bytes.map { UInt8(bitPattern: $0) }) }
        let length = socklen_t(MemoryLayout<sockaddr_un>.size)
        address.sun_len = UInt8(length)
        let result = withUnsafePointer(to: &address) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { Darwin.connect(fd, $0, length) }
        }
        if result != 0 {
            if errno == ENOENT || errno == ECONNREFUSED { return ["idle": true] }
            return nil
        }
        var uid: uid_t = 0
        var gid: gid_t = 0
        guard getpeereid(fd, &uid, &gid) == 0, uid == getuid() else { return nil }
        do {
            try handle.write(contentsOf: frame)
            var reply = Data()
            while reply.count <= 131072 {
                guard let part = try handle.read(upToCount: 8192), !part.isEmpty else { return nil }
                reply.append(part)
                if reply.last == 10 {
                    return try JSONSerialization.jsonObject(with: reply) as? [String: Any]
                }
            }
        } catch { return nil }
        return nil
    }
}
