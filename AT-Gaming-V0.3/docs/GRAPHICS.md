# Graphics notes

Intel uses i915 + Mesa. AMD uses amdgpu + Mesa with firmware where available.
NVIDIA driver support depends on the precise GPU generation; identify it using:
`lspci -nnk | grep -A3 -Ei 'VGA|3D|Display'`
Then follow https://wiki.debian.org/NvidiaGraphicsDrivers

For supported Mesa hybrid systems: `DRI_PRIME=1 <application>`.
External GPU enclosures also require compatible host firmware, PCIe/Thunderbolt/USB4 support, and adequate power.
