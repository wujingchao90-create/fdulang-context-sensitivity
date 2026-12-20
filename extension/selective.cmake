# Build-only derivative of the frozen Lab3 solver. Refuse ambiguous edits.
set(solver_path "${CMAKE_CURRENT_SOURCE_DIR}/vendor/fdulang/src/interprocedural.cpp")
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${solver_path}")
file(READ "${solver_path}" solver)
function(replace_in_solver old new)
    string(FIND "${solver}" "${old}" first)
    string(FIND "${solver}" "${old}" last REVERSE)
    if(first EQUAL -1 OR NOT first EQUAL last)
        message(FATAL_ERROR "Expected exactly one occurrence in the Lab3 solver of: ${old}")
    endif()
    string(REPLACE "${old}" "${new}" edited "${solver}")
    set(solver "${edited}" PARENT_SCOPE)
endfunction()

replace_in_solver("AnalysisResult analyze_inter(" "AnalysisResult analyze_selective(")
replace_in_solver("std::vector<bool> recursive_;" [=[std::vector<bool> recursive_;
    std::vector<std::size_t> incoming_sites_;]=])

# The additional scan runs within each InterSolver constructor, including
# during calibration and every timed solve. Count call nodes, not callers.
replace_in_solver("recursive_(recursive_functions(program)) {" [=[recursive_(recursive_functions(program)),
          incoming_sites_(program.functions.size(), 0) {
        for (const auto& fn : program.functions)
            for (const auto& n : fn.nodes)
                if (n.kind == NodeKind::Call) ++incoming_sites_[n.callee];]=])

# The same complete caller dependency is still registered by process_call.
replace_in_solver(
    "const auto calls = next_context(caller.calls, node.call_id, options_.context_depth);"
    [=[const auto calls = incoming_sites_[node.callee] == 1
            ? caller.calls
            : next_context(caller.calls, node.call_id, options_.context_depth);]=])
file(WRITE "${CMAKE_CURRENT_BINARY_DIR}/selective.cpp" "${solver}")
