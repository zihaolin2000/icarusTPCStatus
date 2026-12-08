inc() { for p in "$@"; do v=${p^^}_INC; printf -- "-I%s " "${!v}"; done; }
lib() { for p in "$@"; do v=${p^^}_LIB; printf -- "-L%s -Wl,-rpath,%s " "${!v}" "${!v}"; done; }
P="gallery canvas canvas_root_io cetlib cetlib_except lardataobj larcoreobj fhiclcpp messagefacility hep_concurrency boost clhep"
g++ -O2 -std=c++17 dump_event.cc -o dump_event $(inc $P) -I$ROOT_INC -I$CLHEP_INC -I$TBB_INC $(lib $P) \
  -lgallery -lcanvas -lcanvas_root_io -lcetlib -lcetlib_except -llardataobj_RawData $(root-config --libs)
