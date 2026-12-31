// Original test model for the delivery template: a desk organizer
// (oval tray + three open cups). It does not copy any commercial product.
#include "engine/saql.hpp"
using saql::V;

void product(saql::Scene& s){
  // tray: floor, rim and underside of an oval dish
  s.patch("tray_floor",64,4,0xB98A5E,.6,0,V{0,0,0},V{0,0,0},V{1,0,0},0,[](double u,double v){
    double a=u*saql::tau, r=.002+.998*v;
    return V{1.0*r*cos(a),-.45,-.62*r*sin(a)};
  });
  s.patch("tray_rim",64,4,0xB98A5E,.6,0,V{0,0,0},V{0,0,0},V{1,0,0},0,[](double u,double v){
    double a=u*saql::tau;
    return V{(1.0+.05*v)*cos(a),-.45+.14*v,-(.62+.05*v)*sin(a)};
  });
  s.patch("tray_under",64,4,0xB98A5E,.6,0,V{0,0,0},V{0,0,0},V{1,0,0},0,[](double u,double v){
    double a=u*saql::tau, r=1.0-.998*v;
    return V{r*cos(a),-.451,-.62*r*sin(a)};
  });
  // three cups of different heights, placed unevenly so rotation is visible
  struct Cup{const char* id; double x,z,r,h;};
  const Cup cups[]={{"cup1",-.52,-.08,.25,.95},{"cup2",.08,.12,.22,.65},{"cup3",.58,-.02,.18,.42}};
  for(const Cup& c:cups){
    s.patch(c.id,48,4,0x3D6E73,.4,.05,V{0,0,0},V{0,0,0},V{1,0,0},0,[=](double u,double v){
      double a=u*saql::tau;
      return V{c.x+c.r*cos(a),-.45+c.h*v,c.z-c.r*sin(a)};
    });
  }
}
