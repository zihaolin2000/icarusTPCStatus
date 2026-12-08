// Per-channel pedestal and noise from decoded ICARUS TPC RawDigits (stored by the decoder; no waveform loop).
// Usage: ped_stats <output.root> <decoded_art_file> [more files...]
// Tree "ped": one entry per event and channel. ped = RAW GetPedestal() (baseline from the decoder's
// per-event fit), sigRaw = RAW GetSigma() (full RMS, before noise removal), sigFilt = filtered GetSigma().
#include "gallery/Event.h"
#include "gallery/Handle.h"
#include "canvas/Utilities/InputTag.h"
#include "lardataobj/RawData/RawDigit.h"
#include "TFile.h"
#include "TTree.h"
#include <iostream>
#include <string>
#include <unordered_map>
#include <vector>

int main(int argc, char** argv)
{
  if (argc < 3) { std::cerr << "Usage: " << argv[0] << " <output.root> <input files...>\n"; return 1; }
  std::vector<std::string> files(argv + 2, argv + argc);
  const std::vector<std::string> tpcs = {"EE", "EW", "WE", "WW"};
  TFile out(argv[1], "RECREATE");
  TTree tree("ped", "Per-channel pedestal and noise");
  int run, event, channel; unsigned int timeSec; float ped, sigRaw, sigFilt;
  tree.Branch("run", &run); tree.Branch("event", &event); tree.Branch("timeSec", &timeSec);
  tree.Branch("channel", &channel); tree.Branch("ped", &ped);
  tree.Branch("sigRaw", &sigRaw); tree.Branch("sigFilt", &sigFilt);
  for (gallery::Event ev(files); !ev.atEnd(); ev.next()) {
    auto const& aux = ev.eventAuxiliary();
    run = aux.run(); event = aux.event(); timeSec = aux.time().timeHigh();
    for (auto const& t : tpcs) {
      gallery::Handle<std::vector<raw::RawDigit>> hr, hf;
      if (!ev.getByLabel(art::InputTag("daqTPCROI", "PHYSCRATEDATATPC" + t + "RAW"), hr)) continue;
      std::unordered_map<int, float> filt;
      if (ev.getByLabel(art::InputTag("daqTPCROI", "PHYSCRATEDATATPC" + t), hf))
        for (auto const& d : *hf) filt[d.Channel()] = d.GetSigma();
      for (auto const& d : *hr) {
        channel = d.Channel(); ped = d.GetPedestal(); sigRaw = d.GetSigma();
        auto it = filt.find(channel); sigFilt = it == filt.end() ? -1.f : it->second;
        tree.Fill();
      }
    }
    std::cout << "run " << run << " event " << event << " time " << timeSec << std::endl;
  }
  out.Write();
  return 0;
}
