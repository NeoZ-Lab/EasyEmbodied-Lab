"""Expose a read-only probe on the exact pinned OpenPI JEPA-WAM dependency."""
import hashlib
from paths import DATA


BASE_HASH = "16b08c422632a744e99f0774887081998e72d505ddac0c0cf0a9c2df22db3685"
SOURCE = DATA / "deps/openpi-jepawam/src/openpi/models/pi0.py"
PATCHES = [
    ('        noise: at.Float[at.Array, "b ah ad"] | None = None,\n    ) -> _model.Actions:',
     '        noise: at.Float[at.Array, "b ah ad"] | None = None,\n'
     '        return_probe: bool = False,\n    ):'),
    ('        _, kv_cache = self.PaliGemma.llm([prefix_tokens, None]',
     '        (prefix_hidden, _), kv_cache = self.PaliGemma.llm([prefix_tokens, None]'),
    ('        return x_0\n',
     '''        if return_probe:
            # Reuse the prefill that produced the policy KV cache. No second forward pass.
            def pool(hidden):
                return hidden.astype(jnp.float32).mean(axis=1)
            z = jnp.concatenate((pool(prefix_hidden[:, :256]), pool(prefix_hidden[:, 256:512])), axis=-1)
            probes = {"z": z}
            if self.use_vjepa_aux:
                q = prefix_hidden[:, -self.vjepa_num_queries:]
                probes["q"] = pool(q)
                probes["prediction"] = self.predict_vjepa_target(q).astype(jnp.float16)
            return x_0, probes
        return x_0
'''),
]


def prepare():
    original = SOURCE.with_suffix(".py.orig")
    text = (original if original.exists() else SOURCE).read_text()
    if hashlib.sha256(text.encode()).hexdigest() != BASE_HASH:
        raise RuntimeError("Unexpected OpenPI commit. Check dependency version")
    patched = text
    for before, after in PATCHES:
        if patched.count(before) != 1:
            raise ValueError("Unrecognized OpenPI sampler")
        patched = patched.replace(before, after)
    if SOURCE.read_text() == patched:
        return
    if SOURCE.read_text() != text:
        raise ValueError("Found a custom sampler. Will not overwrite it")
    if not original.exists():
        original.write_text(text)
    staged = SOURCE.with_suffix(".py.tmp")
    staged.write_text(patched)
    staged.replace(SOURCE)


if __name__ == "__main__":
    prepare()
