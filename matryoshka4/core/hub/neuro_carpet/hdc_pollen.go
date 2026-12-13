package neuro_carpet

import (
	"hash/fnv"
	"math/bits"
)

type HDCPollen [160]uint64

func EncodePollen(tags ...string) HDCPollen {
	var p HDCPollen
	for _, tag := range tags {
		if tag == "" {
			continue
		}
		h := fnv.New64a()
		_, _ = h.Write([]byte(tag))
		seed := h.Sum64()
		for i := 0; i < 160; i++ {
			seed ^= seed << 13
			seed ^= seed >> 7
			seed ^= seed << 17
			p[i] ^= seed
		}
	}
	return p
}

func (a HDCPollen) Similarity(b HDCPollen) float32 {
	var diff int
	for i := 0; i < 160; i++ {
		diff += bits.OnesCount64(a[i] ^ b[i])
	}
	return 1.0 - float32(diff)/10240.0
}
