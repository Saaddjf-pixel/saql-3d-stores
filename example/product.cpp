// مثال صغير: أباجورة من ثلاثة أسطح (غطاء، عمود، قاعدة)
// A tiny SAQL example: a table lamp made of three patches.
#include "engine/saql.hpp"
using saql::V;

void product(saql::Scene& s){
  // الغطاء: شريط مخروطي يرتفع قليلًا عند الفتح (travel)
  s.patch("shade",64,16,0xE8D9B5,.6,0,V{0,0,0},V{0,.35,0},V{1,0,0},0,[](double u,double v){
    double a=u*saql::tau, r=.55+.35*v;
    return V{r*cos(a),.95-.7*v,-r*sin(a)};
  });
  // العمود المعدني
  s.patch("stem",24,4,0xC9A24B,.25,.8,V{0,0,0},V{0,0,0},V{1,0,0},0,[](double u,double v){
    double a=u*saql::tau;
    return V{.04*cos(a),.25-.5*v,-.04*sin(a)};
  });
  // القاعدة الخشبية
  s.patch("base",64,16,0x7A4A2A,.35,.1,V{0,0,0},V{0,0,0},V{1,0,0},0,[](double u,double v){
    double a=u*saql::tau, r=.3+.1*sin(v*3.14159265);
    return V{r*cos(a),-.25-.6*v,-r*sin(a)};
  });
  // The three surfaces above are symmetric around Y, so turning them looks like
  // nothing moved. These two front details make the rotation visible.
  // Three fabric seams, 120 degrees apart, so one is always in view
  // (they open together with the shade)
  const char* seams[] = {"seam1","seam2","seam3"};
  for(int k=0;k<3;k++){
    double start=(.75+k/3.0)*saql::tau;
    s.patch(seams[k],4,16,0x8A6A3B,.7,0,V{0,0,0},V{0,.35,0},V{1,0,0},0,[=](double u,double v){
      double a=start+(u-.5)*.14, r=.556+.35*v;
      return V{r*cos(a),.95-.7*v,-r*sin(a)};
    });
  }
  // Brass switch knob on the base
  s.patch("knob",24,12,0xC9A24B,.25,.8,V{0,0,0},V{0,0,0},V{1,0,0},0,[](double u,double v){
    double a=u*saql::tau, b=(.002+.996*v)*3.14159265;
    return V{.07*sin(b)*cos(a),-.55+.07*cos(b),.41-.07*sin(b)*sin(a)};
  });
}
