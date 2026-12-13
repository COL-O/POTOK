package neuro_carpet

import "math"

type CfCCell struct {
	State   float32
	TauBase float32
	WIn     float32
	WRec    float32
	Bias    float32
}

func (c *CfCCell) Step(input float32, dtMs float32) float32 {
	if dtMs <= 0 {
		dtMs = 1.0
	}
	gateArg := -(c.TauBase + float32(math.Abs(float64(input)))) * (dtMs / 1000.0)
	sigma := float32(1.0 / (1.0 + math.Exp(float64(-gateArg))))
	g := float32(math.Tanh(float64(c.WIn*input + c.WRec*c.State + c.Bias)))
	h := float32(math.Tanh(float64(c.WIn*input - c.Bias)))
	c.State = sigma*g + (1.0-sigma)*h
	return c.State
}

type NCPFlower struct {
	Name       string
	TargetDept string
	InterState [6]float32
	MotorState [2]float32
	WInInter   [6][16]float32
	WInterMot  [2][6]float32
}

func NewDefaultFlower(name, targetDept string) *NCPFlower {
	f := &NCPFlower{Name: name, TargetDept: targetDept}
	for i := 0; i < 6; i++ {
		for j := 0; j < 16; j++ {
			if (i+j)%3 == 0 {
				f.WInInter[i][j] = 0.35
			} else if (i+j)%5 == 0 {
				f.WInInter[i][j] = -0.25
			}
		}
		f.WInterMot[0][i] = 0.45
		f.WInterMot[1][i] = 0.55
	}
	return f
}

func (f *NCPFlower) Forward(ripple [16]float32) [2]float32 {
	for i := 0; i < 6; i++ {
		var sum float32
		for j := 0; j < 16; j++ {
			if f.WInInter[i][j] != 0 {
				sum += f.WInInter[i][j] * ripple[j]
			}
		}
		f.InterState[i] = 0.6*f.InterState[i] + 0.4*float32(math.Tanh(float64(sum)))
	}
	for m := 0; m < 2; m++ {
		var sum float32
		for i := 0; i < 6; i++ {
			sum += f.WInterMot[m][i] * f.InterState[i]
		}
		f.MotorState[m] = float32(math.Tanh(float64(sum)))
	}
	return f.MotorState
}
