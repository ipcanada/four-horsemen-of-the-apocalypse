# BIOS checklist (Lenovo ThinkStation P920)

These settings were not flipped on a machine while this repo was written.
Menu names vary by BIOS revision; find the setting, don't trust a click-path.

- Enable Intel Virtualization Technology (VT-x).
- Enable Intel VT-d (directed I/O). The host kernel parameters in `kernel.md` do nothing useful without it.
- Enable Above 4G Decoding. The 3090 BARs do not fit under 4 GiB, and four of them certainly do not.
- Resizable BAR: optional. The llm.asm quick start does not require it. Leave it however the board is stable. See `docs/open-questions.md`.
- Boot in UEFI. Disable CSM.
- SR-IOV is not used.
- A typical P920 has Xeon CPUs and no iGPU. Binding all four 3090s to vfio removes the local console. Decide how you will reach the host (IPMI, serial, or an onboard management NIC) before that bind. This is untested here.
- Record the BIOS version next to the inventory you actually boot.

Do not add a software GPU power cap later. The point of the external supply is that the cards run at board power. Whether this chassis and that supply are happy together is an electrical question this repo does not answer and has not tried.
