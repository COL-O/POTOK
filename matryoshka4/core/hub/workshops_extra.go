package main

import (
	"fmt"
	svg "github.com/ajstarks/svgo/float"
	"github.com/bits-and-blooms/bitset"
	"github.com/dhconnelly/rtreego"
	"os"
	"path/filepath"
	"periph.io/x/conn/v3/physic"
)

type geoSpot struct {
	name string
	loc  rtreego.Point
}

func (g geoSpot) Bounds() rtreego.Rect { return g.loc.ToRect(0.05) }
func extraDrakonStats(param string) string {
	bs := bitset.New(8).Set(0).Set(1)
	return fmt.Sprintf("bitset:%d chromem:%d", bs.Count(), len(drakonEng.QueryCase(param)))
}
func extraGeoNeighbors() int {
	rt := rtreego.NewTree(2, 4, 16)
	rt.Insert(geoSpot{name: "Поляна_1", loc: rtreego.Point{39.19, 51.68}})
	rt.Insert(geoSpot{name: "Склад_2", loc: rtreego.Point{39.22, 51.69}})
	return len(rt.NearestNeighbors(2, rtreego.Point{39.19, 51.68}))
}
func extraWriteSvg(inDir string, opt float64) string {
	p := filepath.Join(inDir, "detail_plan.svg")
	if f, err := os.Create(p); err == nil {
		c := svg.New(f)
		c.Start(240, 160)
		c.Rect(20.0, 20.0, 160.0, 100.0, "fill:#dbeafe;stroke:#1d4ed8;stroke-width:2")
		c.Text(100.0, 75.0, fmt.Sprintf("40x25x10 (%.2f)", opt), "text-anchor:middle;font-size:12px")
		c.End()
		_ = f.Close()
	}
	return p
}
func extraTempNorm() string { return (physic.ZeroCelsius + 24*physic.Kelvin).String() }
