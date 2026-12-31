"""Option A: Compact Entity-Centric Transformer Policy & Value Network (~15M-30M).

Designed to train on RTX PRO 6000 (96GB) and deploy locally on RX 6750 GRE 12GB
with <400MB VRAM and <10ms/step latency. PyTorch is imported lazily so the core
package stays lightweight on non-training hosts.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class EntityPolicyConfig:
    d_model: int = 256
    num_layers: int = 4
    num_heads: int = 8
    ffn_dim: int = 1024
    num_action_types: int = 13
    dropout: float = 0.0


def build_entity_policy_network(config: EntityPolicyConfig) -> Any:
    """Construct the PyTorch Entity-Centric Transformer backbone (requires `train` extra)."""
    import torch
    from torch import nn

    class EntityPolicyNet(nn.Module):
        def __init__(self, cfg: EntityPolicyConfig) -> None:
            super().__init__()
            self.cfg = cfg
            encoder_layer = nn.TransformerEncoderLayer(
                d_model=cfg.d_model,
                nhead=cfg.num_heads,
                dim_feedforward=cfg.ffn_dim,
                dropout=cfg.dropout,
                batch_first=True,
                norm_first=True,
            )
            self.encoder = nn.TransformerEncoder(encoder_layer, num_layers=cfg.num_layers)
            self.action_type_head = nn.Linear(cfg.d_model, cfg.num_action_types)
            self.value_head = nn.Sequential(
                nn.Linear(cfg.d_model, cfg.d_model // 2),
                nn.GELU(),
                nn.Linear(cfg.d_model // 2, 1),
            )

        def forward(
            self,
            entity_tokens: torch.Tensor,
            key_padding_mask: torch.Tensor | None = None,
        ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
            # entity_tokens[:, 0] is the global CLS token; remaining tokens are board/bench/shop/ally entities
            hidden = self.encoder(entity_tokens, src_key_padding_mask=key_padding_mask)
            global_repr = hidden[:, 0, :]
            action_type_logits = self.action_type_head(global_repr)
            value = self.value_head(global_repr).squeeze(-1)
            return action_type_logits, value, hidden

    return EntityPolicyNet(config)
