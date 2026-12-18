# SPDX-FileCopyrightText: Copyright (c) 2026 Fidel Makatia
# SPDX-License-Identifier: Apache-2.0
"""NVIDIA `NVlabs/neural_rx`-Architecture 5G/6G NR PUSCH Multi-Antenna Neural Receiver for GPU O-DU.

Implements the canonical depthwise-separable 2D time-frequency `ResidualBlock2D` resource-grid CNN
used in NVIDIA Sionna / `NVlabs/neural_rx` to jointly perform:
  1. Decompanding & quantization-noise mitigation on O-RAN Split-7.2x compressed fronthaul grids (`BFP9` / `AI-FH4`),
  2. Multi-antenna DMRS channel interpolation & inter-carrier/phase-noise tracking across `[N_sym, N_sc]`, and
  3. Direct soft Log-Likelihood Ratio (LLR) demapping into `sionna.phy.fec.ldpc.LDPC5GDecoder`,
with native export to ONNX for TensorRT / CUDA ExecutionProvider benchmarking on NVIDIA GPUs.
"""

from __future__ import annotations

from pathlib import Path

import torch
import torch.nn as nn


class ResidualBlock2D(nn.Module):
    """Pre-activated 2D Time-Frequency Separable Residual Block (`NVlabs/neural_rx` architecture)."""

    def __init__(self, channels: int, dilation_f: int = 1, dilation_t: int = 1) -> None:
        super().__init__()
        self.norm1 = nn.GroupNorm(num_groups=8, num_channels=channels)
        self.act1 = nn.SiLU()
        self.dw1 = nn.Conv2d(
            channels,
            channels,
            kernel_size=(3, 3),
            padding=(dilation_t, dilation_f),
            dilation=(dilation_t, dilation_f),
            groups=channels,
            bias=False,
        )
        self.pw1 = nn.Conv2d(channels, channels, kernel_size=1)

        self.norm2 = nn.GroupNorm(num_groups=8, num_channels=channels)
        self.act2 = nn.SiLU()
        self.dw2 = nn.Conv2d(
            channels,
            channels,
            kernel_size=(3, 3),
            padding=(1, 1),
            groups=channels,
            bias=False,
        )
        self.pw2 = nn.Conv2d(channels, channels, kernel_size=1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        z = self.pw1(self.dw1(self.act1(self.norm1(x))))
        z = self.pw2(self.dw2(self.act2(self.norm2(z))))
        return x + z


class PUSCHNeuralReceiverODU(nn.Module):
    """GPU O-DU 5G/6G NR PUSCH Neural Receiver mapping Split-7.2x Fronthaul Resource Grids to Soft LLRs.

    Input Tensor `x` shape: `[B, C_in, N_sym, N_sc]` where:
      `C_in = 4 * N_rx + num_bits_per_symbol + 4` (`26` channels for `4T4R` 64-QAM PUSCH):
        - `2 * N_rx` channels          : Phase-aligned per-antenna matched branches `[Re(Z_rx), Im(Z_rx)]`
        - `2 * N_rx` channels          : Raw 2-DMRS linear pilot channel estimates `[Re(H_ls), Im(H_ls)]`
        - `2` channels                 : Multi-antenna MRC soft symbol grid `[Re(X_mrc), Im(X_mrc)]`
        - `num_bits_per_symbol` ch     : Initial Gray-coded soft demapper LLRs (residual anchor)
        - `1` channel                  : DMRS pilot binary indicator mask (`1.0` on pilot symbols, `0.0` on data)
        - `1` channel                  : Log10 post-combining effective noise variance `log10(sigma_eff^2)`
    Output Tensor `llrs` shape: `[B, num_bits_per_symbol, N_sym, N_sc]`
      (following Sionna PHY convention: positive LLR => `P(b = 1) > P(b = 0)`!).
    """

    def __init__(
        self,
        num_rx_ant: int = 4,
        num_bits_per_symbol: int = 6,
        hidden_channels: int = 64,
    ) -> None:
        super().__init__()
        self.num_rx_ant = int(num_rx_ant)
        self.num_bits_per_symbol = int(num_bits_per_symbol)
        in_ch = 4 * self.num_rx_ant + self.num_bits_per_symbol + 4
        self.llr_ch_start = 4 * self.num_rx_ant + 2
        self.llr_ch_end = self.llr_ch_start + self.num_bits_per_symbol

        self.in_conv = nn.Conv2d(in_ch, hidden_channels, kernel_size=(3, 3), padding=(1, 1))
        self.blocks = nn.Sequential(
            ResidualBlock2D(hidden_channels, dilation_f=1, dilation_t=1),
            ResidualBlock2D(hidden_channels, dilation_f=2, dilation_t=1),
            ResidualBlock2D(hidden_channels, dilation_f=4, dilation_t=2),
            ResidualBlock2D(hidden_channels, dilation_f=1, dilation_t=1),
        )
        self.out_norm = nn.GroupNorm(num_groups=8, num_channels=hidden_channels)
        self.out_act = nn.SiLU()
        self.out_conv = nn.Conv2d(hidden_channels, self.num_bits_per_symbol, kernel_size=1)
        nn.init.zeros_(self.out_conv.weight)
        nn.init.zeros_(self.out_conv.bias)
        self.llr_scale = nn.Parameter(torch.ones(1, self.num_bits_per_symbol, 1, 1))

    @property
    def num_parameters(self) -> int:
        return sum(p.numel() for p in self.parameters())

    def forward(self, feat_grid: torch.Tensor) -> torch.Tensor:
        llr_prior = feat_grid[:, self.llr_ch_start : self.llr_ch_end, :, :]
        h = self.in_conv(feat_grid)
        h = self.blocks(h)
        delta_llr = self.out_conv(self.out_act(self.out_norm(h)))
        return self.llr_scale * llr_prior + delta_llr

    def export_onnx(self, onnx_path: str | Path, num_ofdm_symbols: int = 14, num_subcarriers: int = 192) -> Path:
        """Export trained GPU O-DU Neural Receiver to ONNX for TensorRT / CUDA ExecutionProvider deployment."""
        out_p = Path(onnx_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        was_training = self.training
        orig_dev = next(self.parameters()).device
        self.eval().cpu()
        in_ch = 4 * self.num_rx_ant + self.num_bits_per_symbol + 4
        dummy = torch.randn(1, in_ch, num_ofdm_symbols, num_subcarriers, dtype=torch.float32)
        torch.onnx.export(
            self,
            dummy,
            str(out_p),
            input_names=["fronthaul_pusch_grid"],
            output_names=["pusch_soft_llrs"],
            dynamic_axes={
                "fronthaul_pusch_grid": {0: "batch_size"},
                "pusch_soft_llrs": {0: "batch_size"},
            },
            opset_version=17,
            dynamo=False,
        )
        self.to(orig_dev)
        if was_training:
            self.train()
        return out_p
