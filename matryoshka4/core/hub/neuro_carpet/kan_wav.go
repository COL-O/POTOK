package neuro_carpet

import "math"

type KanWavEdge struct {
	FromID      uint64
	ToID        uint64
	Coeffs      [5]float32
	WavScale    float32
	WavShift    float32
	Solidarity  float32
	LastSpikeMs int64
}

func (e *KanWavEdge) Eval(x float32, dtMs int64) float32 {
	xn := float32(math.Tanh(float64(x)))
	t0 := float32(1.0)
	t1 := xn
	t2 := 2*xn*t1 - t0
	t3 := 2*xn*t2 - t1
	t4 := 2*xn*t3 - t2
	kanVal := e.Coeffs[0]*t0 + e.Coeffs[1]*t1 + e.Coeffs[2]*t2 + e.Coeffs[3]*t3 + e.Coeffs[4]*t4

	scale := e.WavScale
	if scale <= 0.05 {
		scale = 1.0
	}
	u := (xn - e.WavShift) / scale
	u2 := u * u
	wavVal := (1.0 - u2) * float32(math.Exp(float64(-0.5*u2)))

	out := (0.75*kanVal + 0.25*wavVal) * e.Solidarity
	if dtMs > 0 {
		decay := float32(math.Exp(-float64(dtMs) / 6000.0))
		out *= (0.65 + 0.35*decay)
	}
	return out
}

func (e *KanWavEdge) UpdateSTDP(x float32, dopamine float32, lr float32) {
	xn := float32(math.Tanh(float64(x)))
	basis := [5]float32{1.0, xn, 2*xn*xn - 1.0, 4*xn*xn*xn - 3*xn, 8*xn*xn*xn*xn - 8*xn*xn + 1.0}
	for i := 0; i < 5; i++ {
		e.Coeffs[i] += lr * dopamine * basis[i]
		if e.Coeffs[i] > 3.0 {
			e.Coeffs[i] = 3.0
		} else if e.Coeffs[i] < -3.0 {
			e.Coeffs[i] = -3.0
		}
	}
}
