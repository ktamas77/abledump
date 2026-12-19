// Reads MIDI ports for abledump, which starts this program and reads what it prints.
//
//   P <port number> <port name>                          a port that is read from now on
//   M <unix time> <port number> <status> <data 1> <data 2>   one message from that port
//
// Arguments: parts of port names. A port is read if its name has one of them; without arguments
// every port is. System messages (clock, sysex) are left out.
import CoreMIDI
import Foundation

for fd in 3..<min(getdtablesize(), 65536) { close(fd) }  // what the parent had open is not ours
signal(SIGPIPE, SIG_DFL)  // end when nobody reads us any more
setvbuf(stdout, nil, _IOLBF, 0)

let wanted = Array(CommandLine.arguments.dropFirst())
let dataOffset = MemoryLayout<MIDIPacket>.offset(of: \MIDIPacket.data) ?? 10
let lock = NSLock()
var client = MIDIClientRef()
var ports: [MIDIPortRef] = []
var known: [MIDIEndpointRef: Int] = [:]  // a source that is read, and its number

func name(_ endpoint: MIDIEndpointRef) -> String {
    var s: Unmanaged<CFString>?
    MIDIObjectGetStringProperty(endpoint, kMIDIPropertyDisplayName, &s)
    return (s?.takeRetainedValue() as String?) ?? "?"
}

func say(_ line: String) {
    lock.lock()
    print(line)
    fflush(stdout)
    lock.unlock()
}

func read(_ number: Int, _ list: UnsafePointer<MIDIPacketList>) {
    let now = String(format: "%.3f", Date().timeIntervalSince1970)
    for packet in list.unsafeSequence() {
        let start = UnsafeRawPointer(packet).advanced(by: dataOffset)
        let bytes = UnsafeRawBufferPointer(start: start, count: Int(packet.pointee.length))
        var i = 0
        while i < bytes.count {
            let status = bytes[i]
            if status < 0x80 || status >= 0xF0 { i += 1; continue }  // sysex and its data, clock
            let length = (status & 0xF0 == 0xC0 || status & 0xF0 == 0xD0) ? 2 : 3
            guard i + length <= bytes.count else { break }
            say("M \(now) \(number) \(status) \(bytes[i + 1]) \(length == 3 ? bytes[i + 2] : 0)")
            i += length
        }
    }
}

func connect() {  // every wanted source: also one that was plugged in later, or again
    for i in 0..<MIDIGetNumberOfSources() {
        let source = MIDIGetSource(i)
        let title = name(source)
        if let number = known[source] {
            MIDIPortConnectSource(ports[number], source, nil)  // again does no harm
            continue
        }
        if !wanted.isEmpty && !wanted.contains(where: { title.localizedCaseInsensitiveContains($0) }) { continue }
        let number = known.count
        known[source] = number
        var port = MIDIPortRef()  // a port of its own, so that a message says where it came from
        MIDIInputPortCreateWithBlock(client, "in\(number)" as CFString, &port) { list, _ in read(number, list) }
        MIDIPortConnectSource(port, source, nil)
        ports.append(port)
        say("P \(number) \(title)")
    }
}

let status = MIDIClientCreateWithBlock("abledump" as CFString, &client) { notification in
    if notification.pointee.messageID == .msgSetupChanged { DispatchQueue.main.async { connect() } }
}
if status != noErr { exit(2) }  // no MIDI on this machine: the script logs that we ended
connect()
Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { _ in
    if getppid() == 1 { exit(0) }  // the parent is gone
}
RunLoop.main.run()
